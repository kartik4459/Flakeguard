import math
import xml.etree.ElementTree as ET

MAX_REPORT_ELEMENTS = 100_000
MAX_REPORT_DEPTH = 128


class ReportTreeBuilder(ET.TreeBuilder):
    def __init__(self, bounded):
        super().__init__()
        self.bounded = bounded
        self.elements = self.depth = 0

    def start(self, tag, attrs):
        if self.bounded:
            self.elements += 1
            self.depth += 1
            if self.elements > MAX_REPORT_ELEMENTS or self.depth > MAX_REPORT_DEPTH:
                raise ValueError("JUnit XML exceeds the element or nesting limit.")
        return super().start(tag, attrs)

    def end(self, tag):
        if self.bounded:
            self.depth -= 1
        return super().end(tag)

    def doctype(self, name, public_id, system_id):
        raise ValueError("Document type declarations are unsupported in JUnit reports.")


def read_duration(test_case):
    """Return a duration in seconds, or None if it is unavailable."""
    try:
        seconds = float(test_case.get("time", ""))
    except ValueError:
        return None
    if math.isfinite(seconds) and seconds >= 0:
        return seconds
    return None


def read_message(element):
    """Use the short message when available, or the element's text."""
    if element is None:
        return None
    message = element.get("message", "").strip()
    return message or (element.text or "").strip()


def parse_junit_report(report_path, *, strict=False):
    """Read test case results from a JUnit XML file."""
    parser = ET.XMLParser(target=ReportTreeBuilder(bounded=strict))
    root = ET.parse(report_path, parser=parser).getroot()
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    if root.tag not in ("testsuite", "testsuites"):
        raise ValueError(f"Expected a <testsuite> or <testsuites> root, found <{root.tag}>.")

    results = []
    for test_case in root.iter("testcase"):
        failure = test_case.find("failure")
        error = test_case.find("error")
        skipped = test_case.find("skipped")

        markers = {test_case.get(key, "").strip().lower() for key in ("status", "result")}
        if error is not None or "error" in markers:
            outcome = "ERROR"
        elif failure is not None or markers & {"failed", "failure"}:
            outcome = "FAILED"
        elif skipped is not None or markers & {"notrun", "skipped", "disabled", "ignored", "suppressed"}:
            outcome = "SKIPPED"
        elif not strict or markers <= {"", "run", "passed", "pass", "success", "completed"}:
            outcome = "PASSED"
        else:
            raise ValueError("Unsupported testcase status or result.")

        results.append({
            "name": test_case.get("name") if test_case.get("name", "").strip() else "(unnamed test)",
            "named": bool(test_case.get("name", "").strip()),
            "classname": test_case.get("classname"),
            "source": test_case.get("classname") or test_case.get("file"),
            "file": test_case.get("file"),
            "status": "FAILED" if outcome == "ERROR" else outcome,
            "outcome": outcome,
            "duration": read_duration(test_case),
            "failure_message": read_message(failure),
            "error_message": read_message(error),
            "failure_detail": failure.text if failure is not None else None,
            "error_detail": error.text if error is not None else None,
        })

    return results
