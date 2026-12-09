import argparse
import sys
import xml.etree.ElementTree as ET

from junit_parser import parse_junit_report


def main():
    parser = argparse.ArgumentParser(description="Summarize a JUnit XML test report.")
    parser.add_argument("report", nargs="?", default="report.xml", help="JUnit XML file (default: report.xml)")
    args = parser.parse_args()

    try:
        results = parse_junit_report(args.report)
    except FileNotFoundError:
        print(f"Report file not found: {args.report}", file=sys.stderr)
        return 1
    except (ET.ParseError, OSError, ValueError) as error:
        print(f"Could not read report '{args.report}': {error}", file=sys.stderr)
        return 1

    counts = {"PASSED": 0, "FAILED": 0, "SKIPPED": 0}
    durations = []

    print(f"JUnit report: {args.report}")
    for result in results:
        status = result["status"]
        counts[status] += 1
        name = result["name"]
        if result["source"]:
            name = f"{result['source']}::{name}"
        print(f"{status}  {name}")

        duration = result["duration"]
        if duration is not None:
            durations.append(duration)
            print(f"  Time: {duration:.3f} s")
        if result["failure_message"] is not None:
            print(f"  Failure: {result['failure_message'] or '(no message)'}")
        if result["error_message"] is not None:
            print(f"  Error: {result['error_message'] or '(no message)'}")

    print("\nSummary")
    print(f"Total tests: {len(results)}")
    print(f"Passed: {counts['PASSED']}")
    print(f"Failed (including errors): {counts['FAILED']}")
    print(f"Skipped: {counts['SKIPPED']}")
    if durations:
        print(f"Total recorded test time: {sum(durations):.3f} s ({len(durations)}/{len(results)} tests timed)")
    else:
        print("Total recorded test time: unavailable")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
