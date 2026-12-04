from collections import defaultdict

DEFAULT_MIN_RUNS = 10
OUTCOME_PRIORITY = {"SKIPPED": 0, "PASS": 1, "FAIL": 2}


def analyze_history(history, min_runs=DEFAULT_MIN_RUNS):
    """Count one outcome per test per completed pytest invocation."""
    observations = defaultdict(list)
    for run in history:
        if run["pytest_exit_code"] not in (0, 1):
            continue
        outcomes = {}
        for test in run["tests"]:
            identity = test["identity"]
            status = test["status"]
            previous = outcomes.get(identity, "SKIPPED")
            outcomes[identity] = max(previous, status, key=OUTCOME_PRIORITY.get)
        for identity, status in outcomes.items():
            observations[identity].append({"run_id": run["run_id"], "status": status})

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
            "evidence": evidence,
        }
    return summaries
