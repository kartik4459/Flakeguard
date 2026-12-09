"""Read-only statistical summaries of normalized run observations."""
from collections import defaultdict
from datetime import datetime, timezone
from math import isfinite, sqrt

WINDOW = 5
Z95 = 1.959963984540054


def utc_time(value):
    try:
        instant = datetime.fromisoformat(value)
        if instant.utcoffset() is not None:
            return instant.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def observation(run, status, cases):
    duration = cases[0]["duration"] if len(cases) == 1 and status != "SKIPPED" else None
    if type(duration) not in (int, float) or not isfinite(duration) or duration < 0:
        duration = None
    return {"run_id": run["run_id"], "database_id": run["database_id"], "status": status,
            "timestamp": run["timestamp"], "time_basis": run["time_basis"],
            "duration_seconds": duration, **run["context"]}


def wilson95(failures, n):
    if n == 0:
        return None
    p = failures / n
    z2 = Z95 ** 2
    center = p + z2 / (2 * n)
    radius = Z95 * sqrt((p * (1 - p) + z2 / (4 * n)) / n)
    scale = 1 + z2 / n
    return {"lower": (center - radius) / scale if failures else 0.0,
            "upper": (center + radius) / scale if failures < n else 1.0}


def proportion(rows):
    n = len(rows)
    failures = sum(row["status"] == "FAIL" for row in rows)
    return {"n": n, "failures": failures, "failure_rate": failures / n if n else None}


def duration_stats(rows):
    values = sorted(r["duration_seconds"] for r in rows if r["duration_seconds"] is not None)
    middle = None
    if values:
        # Difference form keeps the average finite even for two very large durations.
        lo, hi = values[(len(values) - 1) // 2], values[len(values) // 2]
        middle = lo + (hi - lo) / 2
    return {"n": len(values), "median_seconds": middle,
            "min_seconds": values[0] if values else None, "max_seconds": values[-1] if values else None}


def sequence(rows):
    changes = current = longest = 0
    previous = None
    for r in rows:
        status = r["status"]
        changes += previous is not None and previous != status
        current = current + 1 if status == "FAIL" else 0
        longest = max(longest, current)
        previous = status
    return {"pairs": max(0, len(rows) - 1), "transitions": changes,
            "current_failure_streak": current, "longest_failure_streak": longest}


def compare_windows(rows, ordered):
    if len(rows) < WINDOW * 2:
        return {"reason": "Requires at least five recent and five earlier scored executions."}
    if not ordered:
        return {"reason": "Requires complete timestamps on the same clock."}
    earlier, recent = rows[:-WINDOW], rows[-WINDOW:]
    if earlier[-1]["timestamp"] == recent[0]["timestamp"]:
        return {"reason": "The windows share a timestamp at their boundary."}
    if len({(r["environment"], r["repository"]) for r in rows}) > 1:
        return {"reason": "The recorded repository or environment varies across observations."}
    old, new = proportion(earlier), proportion(recent)
    difference = new["failure_rate"] - old["failure_rate"]
    old_times, new_times = duration_stats(earlier), duration_stats(recent)
    delta_seconds = None
    if min(old_times["n"], new_times["n"]) >= WINDOW:
        delta_seconds = new_times["median_seconds"] - old_times["median_seconds"]
    return {"reason": None, "historical": old, "recent": new,
            "difference_pp": difference * 100,
            "trend": "Higher recent failure rate" if difference > 0 else
                     "Lower recent failure rate" if difference < 0 else "Equal observed rates",
            "historical_duration": old_times, "recent_duration": new_times,
            "median_change_seconds": delta_seconds}


def environment_comparisons(rows):
    # Restrict each cohort to a common revision, repository and overlapping time span.
    cohorts = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if all(r[k] for k in ("environment", "revision", "repository", "timestamp")):
            cohorts[r["repository"], r["revision"], r["time_basis"]][r["environment"]].append(r)
    comparisons = []
    for (repository, revision, basis), environments in sorted(cohorts.items()):
        groups = {k: v for k, v in environments.items() if len(v) >= WINDOW}
        if len(groups) < 2:
            continue
        start = max(group[0]["timestamp"] for group in groups.values())
        end = min(group[-1]["timestamp"] for group in groups.values())
        rates = []
        for name, group in sorted(groups.items()):
            overlap = [r for r in group if start <= r["timestamp"] <= end]
            if len(overlap) >= WINDOW:
                rates.append({"environment": name, **proportion(overlap)})
        if len(rates) >= 2:
            comparisons.append({"repository": repository, "revision": revision, "time_basis": basis,
                                "start": start, "end": end, "groups": rates})
    return comparisons


def indicators(observations):
    timeline = sorted(observations, key=lambda r: (r["timestamp"] is None, r["timestamp"] or "", r["database_id"]))
    scored = [r for r in timeline if r["status"] != "SKIPPED"]
    sample = proportion(scored)
    ordered = (bool(scored) and all(r["timestamp"] for r in scored)
               and len({r["time_basis"] for r in scored}) == 1)
    return {"failure_rate": sample["failure_rate"], "wilson95": wilson95(sample["failures"], sample["n"]),
            "timeline": timeline, "sequence": sequence(scored) if ordered else None,
            "comparison": compare_windows(scored, ordered), "duration": duration_stats(scored),
            "environment_comparisons": environment_comparisons(scored)}
