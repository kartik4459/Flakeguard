# How FlakeGuard reads test history

Consider a test that passed twice and failed eight times. Its observed failure rate is **80%**. Its inconsistency score is **20%**, because passing was the less frequent outcome. A test that failed ten times has a 100% failure rate and a 0% inconsistency score. Both numbers describe the recorded history. Neither estimates the probability that the test is flaky.

## What counts as one observation

The unit is one named test identity in one eligible run in one project. When an identity occurs several times in one report, failure takes precedence over pass, and pass over skip. This prevents a retry or duplicate case from inflating the sample. The run detail retains every original case, including its diagnostics.

Pytest exits 0 and 1 are eligible. XML imports have an unknown process exit and the platform accepts their reported outcomes. Abnormal exits and unnamed cases are excluded from detection. A JUnit ERROR contributes one failure because that execution did not complete successfully. The raw record still distinguishes an execution error from an assertion failure. A run without the identity contributes nothing.

Let **P** be passing observations, **F** failing observations including errors, **S** skips, and **N = P + F** scored executions. The recorded total is **N + S**. Raw case counts in execution activity can therefore differ from the scored sample.

| Measure | Calculation and interpretation | Sample and missing data |
| --- | --- | --- |
| Observed failure rate | F / N. Multiply by 100 for a percentage. | Uses N scored executions. Undefined at N = 0. |
| Inconsistency score | min(P, F) / N × 100. The range is 0–50%, with 50% representing equal counts. | Uses the same N. Undefined at N = 0. Swapping pass and fail counts yields the same score. |
| Classification | Below the configured minimum, report `INSUFFICIENT HISTORY`. At or above it, mixed outcomes yield `FLAKY CANDIDATE`, only passes yield `CONSISTENTLY PASSING`, only failures yield `CONSISTENTLY FAILING`, and only skips yield `SKIPPED ONLY`. | Uses N + S. The default minimum is 10. For example, one pass, one fail and eight skips meet the default threshold with only two scored runs. Review the sample and its interval alongside the label. |
| 95% Wilson interval | A range of plausible failure proportions under a binomial sampling model. | Uses F and N, including samples below the classification threshold. Null at N = 0. Correlated reruns, selection bias and changing conditions can make the interval overconfident. |

### A small-sample interval

For a two-sided Wilson score interval without continuity correction, set `p = F/N` and `z = 1.959963984540054`. The endpoints are given by

```text
(p + z²/(2N) ± z × sqrt(p(1−p)/N + z²/(4N²))) / (1 + z²/N)
```

With eight failures in ten runs, the range is about **49.0% to 94.3%**. Even zero failures in ten runs has an upper bound of about **27.8%**. Under independent sampling from a stable process, about 95% of intervals constructed this way over repeated samples would cover the underlying failure proportion. These bounds concern the failure proportion alone. [NIST Wilson score method](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)

## Order, changes and timing

The timeline normalizes offset-aware run timestamps to UTC and sorts oldest first. A tie uses the ascending numeric database run ID. That tie-break makes results reproducible but cannot recover the real order within a timestamp. Unparseable, missing and timezone-free timestamps become null and appear last. Legacy runs use the recorded execution timestamp. XML and GitHub artifact imports use receipt time, which can be much later than execution. Reading chronologically by receipt measures changes in arriving evidence.

| Measure | Definition | When it is available and how to read it |
| --- | --- | --- |
| Transitions | Count the changes between adjacent results in the scored sequence. | There are max(N − 1, 0) adjacent pairs. Skips and ineligible runs are omitted. Zero or one scored observation provides no pair. Sequence statistics require N ≥ 1 and a valid timestamp on one clock for every scored observation. |
| Consecutive failure streaks | Current counts trailing failures in that scored sequence. Longest is the maximum length of any failure sequence. A pass resets the count. | Both use N scored observations. A skip between two failures leaves them consecutive **among scored observations**. This differs from the separate post-quarantine recovery rule. The same time requirements apply as for transitions. |
| Recent versus historical | The recent sample is the latest five scored observations. History is **all** earlier scored observations. Each window reports N, F and F/N. The difference is 100 × (recent rate − earlier rate), in percentage points. | At least five scored observations in each window, all dated on the same clock, with a strictly earlier historical boundary. Known repository/environment context must be constant, including presence or absence. A withheld comparison supplies a reason. Unknown context can still conceal changes. |
| Outcome trend | Higher, lower or equal according to the sign of the observed window difference. | Same two samples and gates. Direction is descriptive. A small difference can arise by chance. The five-observation minimum is a display convention, not a statistical significance test. |
| Duration | Report the sample count, median, minimum and maximum of valid scored-run durations in seconds. The median is the middle value, averaging the two middle values for an even sample. | One finite nonnegative value from a single-case scored run qualifies. Zero seconds is valid. Skips, missing or invalid values, and multiple cases for the identity in the same run contribute no timing estimate. Zero valid timings yields null statistics. One timing yields identical range endpoints. |
| Duration change | Recent median minus historical median in seconds. A positive value means the recent sample took longer. | Uses the outcome windows above and at least five valid timings in each. Both timing sample sizes and medians accompany the difference. Missing timings can bias the sample. No elapsed-time, performance-regression or causal prediction is made. |
| Recorded environments | Within an identity, group scored observations by explicitly recorded repository, revision, clock and environment. Show the observed rate, failures and N per environment for a common time span. | Requires nonblank string fields `repository`, `revision`, `environment` in preserved run metadata and valid timestamps. Take labels with at least five observations, intersect their date spans, then require at least five observations per displayed label within that intersection and at least two qualifying labels. Otherwise return an empty list. |

For example, the recorded sequence **PASS, FAIL, SKIPPED, FAIL, PASS, FAIL** has five scored runs, four adjacent scored pairs, three transitions, a longest failure streak of two and a current streak of one. With five earlier passes and five recent failures on distinct days, the observed rate changes from 0/5 to 5/5, or +100 percentage points. If valid durations in those windows were [1, 2, 2, 3, 4] and [2, 3, 4, 5, 6] seconds, the medians would be 2 and 4 seconds and the change +2 seconds. Neither example identifies a cause.

The standard CLI and JUnit importer do not record the execution environment. The migration path preserves extra top-level legacy metadata when it exists. Branches, repository names, job names and filenames alone cannot establish an OS, runner or environment. Even with matched revisions and overlapping dates, machine load, inputs and execution order can differ.

## Recomputing and extending analysis

The API derives indicators at read time from the shared detector's eligible observations. Original case records and archived decisions remain the evidence. The dashboard's project-wide failure rate pools failures and scored observations across the selected identities. The inconsistency score and timing comparisons are per identity. Missing chart days supply no points.

The repository has a deliberate random teaching example and observed outcomes, without independently verified labels for real-world flakiness. A supervised model would lack a validated target. The pure `indicators(observations)` function in `backend/app/indicators.py` provides the extension point for additional validated methods. Future evaluation would need labelled real histories and held-out projects or time periods before making predictive claims.
