from collections import defaultdict

DEFAULT_MIN_RUNS = 10
OUTCOME_PRIORITY = {"SKIPPED": 0, "PASS": 1, "FAIL": 2}


def grouped_outcomes(history, *, include_unknown_exit=False):
    """Yield one outcome and its contributing cases per identity and eligible run."""
    eligible_codes = (0, 1, None) if include_unknown_exit else (0, 1)
    for run in history:
        if run["pytest_exit_code"] not in eligible_codes:
            continue
        cases = defaultdict(list)
        for test in run["tests"]:
            cases[test["identity"]].append(test)
        for identity, results in cases.items():
            status = max((case["status"] for case in results), key=OUTCOME_PRIORITY.__getitem__)
            yield identity, run, status, results


def analyze_history(history, min_runs=DEFAULT_MIN_RUNS, *, include_unknown_exit=False):
    """Count one outcome per test per completed pytest invocation."""
    observations = defaultdict(list)
    for identity, run, status, _ in grouped_outcomes(history, include_unknown_exit=include_unknown_exit):
        observations[identity].append({"run_id": run["run_id"], "status": status})
    return summarize_outcomes(observations, min_runs)


def summarize_outcomes(observations, min_runs):
    summaries = {}
    for identity, evidence in sorted(observations.items()):
        passes = sum(item["status"] == "PASS" for item in evidence)
        failures = sum(item["status"] == "FAIL" for item in evidence)
        skips = len(evidence) - passes - failures
        scored_runs = passes + failures

        if len(evidence) < min_runs:
            classification = "INSUFFICIENT HISTORY"
        elif passes and failures:
            classification = "FLAKY CANDIDATE"
        elif passes:
            classification = "CONSISTENTLY PASSING"
        elif failures:
            classification = "CONSISTENTLY FAILING"
        else:
            classification = "SKIPPED ONLY"

        summaries[identity] = {
            "total": len(evidence),
            "passes": passes,
            "failures": failures,
            "skips": skips,
            "scored_runs": scored_runs,
            "score": min(passes, failures) / scored_runs * 100 if scored_runs else None,
            "classification": classification,
            "evidence": [{"run_id": item["run_id"], "status": item["status"]} for item in evidence],
        }
    return summaries
