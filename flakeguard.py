import argparse
import sys

from flakiness_detector import DEFAULT_MIN_RUNS, analyze_history
from quarantine_manager import add_to_quarantine, load_quarantine, remove_from_quarantine
from run_repeated_tests import load_history, run_repeated_tests


def positive_int(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("enter a positive whole number") from error
    if number < 1:
        raise argparse.ArgumentTypeError("enter a positive whole number")
    return number


def show_history(test_filter):
    found = False
    for run in load_history():
        tests = [test for test in run["tests"] if test_filter is None or test["identity"] == test_filter]
        if not tests:
            continue
        found = True
        print(f"\n{run['timestamp']} | run {run['run_id']} | execution {run['execution']}")
        print(f"  Target: {run['target']} | pytest exit {run['pytest_exit_code']} | {run['report']}")
        for test in tests:
            duration = test["duration"]
            timing = f" ({duration:.3f} s)" if duration is not None else ""
            print(f"  {test['status']} {test['identity']}{timing}")
            for field, label in (("failure_message", "Failure"), ("error_message", "Error")):
                if test[field] is not None:
                    print(f"    {label}: {test[field] or '(no message)'}")
    if not found:
        print("No matching execution history.")


def show_analysis(min_runs):
    summaries = analyze_history(load_history(), min_runs)
    if not summaries:
        print("No completed test executions to analyze.")
        return
    quarantined = {entry["test"] for entry in load_quarantine()}
    print(f"Minimum recorded executions: {min_runs}")
    for identity, result in summaries.items():
        label = " [quarantined]" if identity in quarantined else ""
        score = "unavailable" if result["score"] is None else f"{result['score']:.1f}%"
        print(f"{identity}{label}: {result['classification']}")
        print(f"  {result['total']} executions: {result['passes']} pass, "
              f"{result['failures']} fail, {result['skips']} skipped")
        print(f"  Inconsistency score: {score} ({result['scored_runs']} scored)")


def main():
    parser = argparse.ArgumentParser(description="Collect pytest results and review flaky candidates.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run a pytest file or node repeatedly")
    run.add_argument("--target", required=True, help="pytest file or node ID")
    run.add_argument("--runs", type=positive_int, default=10)
    history = commands.add_parser("history", help="show recorded cases and diagnostics")
    history.add_argument("--test", help="filter by the exact identity printed by analyze")
    analyze = commands.add_parser("analyze", help="show classifications and inconsistency scores")
    analyze.add_argument("--min-runs", type=positive_int, default=DEFAULT_MIN_RUNS)

    quarantine = commands.add_parser("quarantine", help="manage the local review registry")
    actions = quarantine.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="show quarantined tests")
    add = actions.add_parser("add", help="record a detected candidate")
    add.add_argument("--test", required=True)
    add.add_argument("--reason", required=True)
    add.add_argument("--confirm", action="store_true")
    add.add_argument("--min-runs", type=positive_int, default=DEFAULT_MIN_RUNS)
    remove = actions.add_parser("remove", help="remove a test from the registry")
    remove.add_argument("--test", required=True)
    args = parser.parse_args()

    try:
        if args.command == "run":
            return run_repeated_tests(args.target, args.runs)
        if args.command == "history":
            show_history(args.test)
        elif args.command == "analyze":
            show_analysis(args.min_runs)
        elif args.action == "add":
            add_to_quarantine(args.test, args.reason, args.min_runs, args.confirm)
            print(f"Recorded quarantine for {args.test}.")
        elif args.action == "remove":
            remove_from_quarantine(args.test)
            print(f"Removed {args.test} from quarantine.")
        else:
            entries = load_quarantine()
            if not entries:
                print("Quarantine registry is empty.")
            for entry in entries:
                print(f"{entry['test']} | {entry['timestamp']} | {entry['reason']}")
                evidence = entry["evidence"]["evidence"]
                counts = {status: sum(item["status"] == status for item in evidence)
                          for status in ("PASS", "FAIL", "SKIPPED")}
                print(f"  Evidence: {counts['PASS']} pass, {counts['FAIL']} fail, {counts['SKIPPED']} skipped")
    except (OSError, ValueError) as error:
        print(f"FlakeGuard: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
