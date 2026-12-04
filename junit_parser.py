import math
import xml.etree.ElementTree as ET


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


def parse_junit_report(report_path):
    """Read test case results from a JUnit XML file."""
    root = ET.parse(report_path).getroot()
    if root.tag not in ("testsuite", "testsuites"):
        raise ValueError(f"Expected a <testsuite> or <testsuites> root, found <{root.tag}>.")

    results = []
    for test_case in root.iter("testcase"):
        failure = test_case.find("failure")
        error = test_case.find("error")
        skipped = test_case.find("skipped")

        if failure is not None or error is not None:
            status = "FAILED"
        elif skipped is not None:
            status = "SKIPPED"
        else:
            status = "PASSED"

        results.append({
            "name": test_case.get("name") or "(unnamed test)",
            "source": test_case.get("classname") or test_case.get("file"),
            "file": test_case.get("file"),
            "status": status,
            "duration": read_duration(test_case),
            "failure_message": read_message(failure),
            "error_message": read_message(error),
        })

    return results
