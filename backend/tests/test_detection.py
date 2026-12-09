from datetime import datetime, timedelta, timezone

import pytest

from backend.app.indicators import indicators, observation, utc_time, wilson95
from flakiness_detector import analyze_history


def history(statuses):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [{"run_id": str(i), "database_id": i, "pytest_exit_code": 0,
             "timestamp": utc_time((start + timedelta(days=i)).isoformat()), "time_basis": "execution",
             "context": {"environment": None, "revision": None, "repository": None},
             "tests": [{"identity": "test", "status": status, "duration": float(i)}]}
            for i, status in enumerate(statuses)]


def observations(statuses):
    return [observation(r, r["tests"][0]["status"], r["tests"]) for r in history(statuses)]


@pytest.mark.parametrize("passes,failures,skips,label,rate,score", [
    (10, 0, 0, "CONSISTENTLY PASSING", 0, 0), (0, 10, 0, "CONSISTENTLY FAILING", 1, 0),
    (5, 5, 0, "FLAKY CANDIDATE", .5, 50), (2, 8, 0, "FLAKY CANDIDATE", .8, 20),
    (1, 1, 7, "INSUFFICIENT HISTORY", .5, 50), (1, 1, 8, "FLAKY CANDIDATE", .5, 50),
    (0, 1, 0, "INSUFFICIENT HISTORY", 1, 0), (0, 0, 10, "SKIPPED ONLY", None, None),
])
def test_counts_and_classification(passes, failures, skips, label, rate, score):
    statuses = ["PASS"] * passes + ["FAIL"] * failures + ["SKIPPED"] * skips
    summary = analyze_history(history(statuses))["test"]
    assert (summary["classification"], summary["score"], summary["scored_runs"], summary["skips"]) == (
        label, score, passes + failures, skips)
    assert indicators(observations(statuses))["failure_rate"] == rate


@pytest.mark.parametrize("f,n,lower,upper", [
    (0, 1, 0, .7934506856), (1, 1, .2065493144, 1), (0, 10, 0, .2775327999),
    (10, 10, .7224672001, 1), (5, 10, .2365930905, .7634069095), (8, 10, .4901624715, .9433178485),
])
def test_wilson_reference(f, n, lower, upper):
    assert wilson95(f, n) == pytest.approx({"lower": lower, "upper": upper}, abs=1e-9)


@pytest.mark.parametrize("statuses", [[], ["SKIPPED"]])
def test_zero_scored(statuses):
    stats = indicators(observations(statuses))
    assert stats["failure_rate"] is stats["wilson95"] is stats["sequence"] is None
    assert stats["duration"]["n"] == 0 and stats["comparison"]["reason"]


def test_utc_order_ties_and_sequence():
    rows = observations(["PASS", "FAIL", "SKIPPED", "FAIL", "PASS", "FAIL"])
    rows[1]["timestamp"] = utc_time("2025-01-01T05:30:00+05:30")
    result = indicators(rows[::-1])
    assert result["timeline"] == rows
    assert result["sequence"] == {"transitions": 3, "pairs": 4, "current_failure_streak": 1, "longest_failure_streak": 2}
    assert utc_time("2025-01-01") is utc_time(None) is utc_time("invalid") is None
    rows[0]["timestamp"] = None
    assert indicators(rows)["sequence"] is None
    assert indicators(rows)["timeline"][-1]["database_id"] == 0


def test_windows_and_duration_samples():
    rows = observations(["PASS"] * 7 + ["FAIL"] * 5)
    c = indicators(rows)["comparison"]
    assert c["recent"] == {"n": 5, "failures": 5, "failure_rate": 1}
    assert c["historical"] == {"n": 7, "failures": 0, "failure_rate": 0}
    assert c["trend"] == "Higher recent failure rate" and c["difference_pp"] == 100
    assert c["median_change_seconds"] == 6
    rows[-1]["duration_seconds"] = None
    assert indicators(rows)["comparison"]["median_change_seconds"] is None
    for altered in (rows[:9], [{**rows[0], "timestamp": None}, *rows[1:]],
                    [{**rows[0], "time_basis": "receipt"}, *rows[1:]],
                    [{**rows[0], "environment": "other"}, *rows[1:]]):
        assert indicators(altered)["comparison"]["reason"]
    rows[-6]["timestamp"] = rows[-5]["timestamp"]
    assert indicators(rows)["comparison"]["reason"]


def test_invalid_missing_and_ambiguous_duration():
    rows = []
    for i, value in enumerate([None, -1, float("nan"), float("inf"), "1", 0.0, 0.2, 0.6, 0.8]):
        r = history(["PASS"])[0]
        r["database_id"] = i
        r["tests"][0]["duration"] = value
        rows.append(observation(r, "PASS", r["tests"]))
    rows.append(observation(r, "PASS", r["tests"] * 2))
    rows.append(observation(r, "SKIPPED", r["tests"]))
    assert indicators(rows)["duration"] == {"n": 4, "min_seconds": 0, "median_seconds": .4, "max_seconds": .8}


def test_environment_cohorts_require_recorded_comparable_samples():
    rows = observations(["PASS"] * 5)
    other = [{**r, "database_id": r["database_id"] + 5, "status": "FAIL"} for r in rows]
    assert indicators(rows + other)["environment_comparisons"] == []
    for group, name in [(rows, "linux"), (other, "windows")]:
        for r in group:
            r.update(environment=name, revision="abc", repository="team/project")
    result, = indicators(rows + other)["environment_comparisons"]
    assert result["groups"] == [
        {"environment": "linux", "n": 5, "failures": 0, "failure_rate": 0},
        {"environment": "windows", "n": 5, "failures": 5, "failure_rate": 1}]
    assert indicators(rows + other[:4])["environment_comparisons"] == []
    for key, value in [("revision", "def"), ("repository", None), ("timestamp", utc_time("2026-01-01T00:00:00Z"))]:
        assert indicators(rows + [{**r, key: value} for r in other])["environment_comparisons"] == []
