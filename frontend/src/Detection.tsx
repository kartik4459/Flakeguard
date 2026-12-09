import { useState } from "react";
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Empty, Paging } from "./components";
import type { Analysis, Bundle } from "./types";

export function percent(fraction: number | null | undefined) {
  return fraction == null ? "Unavailable" : (fraction * 100).toFixed(1) + "%";
}
export const rateHelp =
  "Failed or errored executions divided by scored executions. Each identity counts once per eligible run.";
export const scoreHelp =
  "Less frequent scored outcome divided by scored executions, times 100. A balanced mix scores 50%.";

export function Statistics({ analysis: a }: { analysis: Analysis }) {
  const m = a.indicators;
  if (!m) return <p>Detailed indicators are unavailable for this history.</p>;
  const n = a.scored_runs ?? a.passes + a.failures;
  const { comparison: c, duration: d, sequence: s } = m;
  return (
    <div className="detection">
      <dl>
        <dt title={rateHelp}>Observed failure rate</dt>
        <dd>
          {percent(m.failure_rate)} · {a.failures} failed of {n} scored
        </dd>
        <dt title={scoreHelp}>Inconsistency score</dt>
        <dd>
          {a.score == null ? "Unavailable" : a.score.toFixed(1) + "%"} ·{" "}
          {a.passes} pass / {a.failures} fail
        </dd>
        <dt title="A skip counts toward the classification threshold and is excluded from scoring.">
          Skipped executions
        </dt>
        <dd>
          {a.skips} of {a.total} recorded
        </dd>
        <dt>95% Wilson interval</dt>
        <dd>
          {m.wilson95
            ? percent(m.wilson95.lower) + " to " + percent(m.wilson95.upper)
            : "Unavailable · no scored executions"}
        </dd>
      </dl>
      <details>
        <summary>How scoring works</summary>
        <p>
          {rateHelp} {scoreHelp} Skips count toward the classification minimum.
          A candidate is a prompt to review mixed outcomes.
        </p>
      </details>
      <small>
        The interval describes uncertainty in the failure rate from {n} scored
        executions. Repeated runs under similar conditions can be correlated,
        making the interval too narrow.
      </small>
      <h3>Outcome sequence</h3>
      {s ? (
        <p>
          {s.transitions} changes across {s.pairs} adjacent scored pairs.{" "}
          Current failure streak {s.current_failure_streak}, longest{" "}
          {s.longest_failure_streak}.
        </p>
      ) : (
        <p>
          Sequence unavailable. Scored observations need dated records on one
          clock.
        </p>
      )}
      <small>
        Skips are omitted between scored outcomes. Tied UTC times use database
        run ID order. Receipt times describe import order.
      </small>
      <h3>Recent versus historical</h3>
      {c.reason !== null ? (
        <p>
          {c.reason} Available sample · {n} scored.
        </p>
      ) : (
        <>
          <p>
            {c.trend} · {c.difference_pp.toFixed(1)} percentage points in{" "}
            {m.timeline.find((r) => r.status !== "SKIPPED")?.time_basis} order.
          </p>
          <p>
            Recent {c.recent.failures}/{c.recent.n} failed (
            {percent(c.recent.failure_rate)}). Earlier {c.historical.failures}/
            {c.historical.n} failed ({percent(c.historical.failure_rate)}).
          </p>
        </>
      )}
      <small>
        Compares the latest five scored executions with all earlier ones. The
        direction describes the samples. Revisions and run conditions may
        differ.
      </small>
      <h3>Recorded duration</h3>
      <p>
        {d.n > 0
          ? `Median ${d.median_seconds} s · range ${d.min_seconds}–${d.max_seconds} s`
          : "No valid scored durations."}{" "}
        · {d.n} of {n} scored.
      </p>
      <small>
        The median is the middle duration. The range spans the shortest and
        longest. Only single-case scored runs with finite, nonnegative seconds
        qualify.
      </small>
      {c.reason === null && c.median_change_seconds !== null ? (
        <figure aria-label="Median duration by observation window">
          <ResponsiveContainer width="100%" height={140}>
            <BarChart
              data={[
                {
                  window: "Earlier",
                  seconds: c.historical_duration.median_seconds,
                },
                { window: "Recent", seconds: c.recent_duration.median_seconds },
              ]}
            >
              <XAxis
                dataKey="window"
                height={45}
                label={{
                  value: "Observation window",
                  position: "insideBottom",
                }}
              />
              <YAxis
                domain={[0, "auto"]}
                label={{ value: "Seconds", angle: -90, position: "insideLeft" }}
              />
              <Tooltip />
              <Bar
                dataKey="seconds"
                name="Median duration"
                unit=" s"
                fill="#51ccb4"
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
          <figcaption>
            Median duration change {c.median_change_seconds} s · recent{" "}
            {c.recent_duration.median_seconds} s (n={c.recent_duration.n}),
            earlier {c.historical_duration.median_seconds} s (n=
            {c.historical_duration.n}).
          </figcaption>
        </figure>
      ) : (
        <p>
          Duration change needs comparable windows with five valid durations
          each.
        </p>
      )}
      {m.environment_comparisons.map((group) => (
        <section
          key={JSON.stringify([
            group.repository,
            group.revision,
            group.time_basis,
          ])}
        >
          <h3>Recorded environments</h3>
          <p>
            {group.repository} · revision {group.revision} · {group.time_basis}{" "}
            time {group.start} to {group.end}
          </p>
          {group.groups.map((g) => (
            <p key={g.environment}>
              {g.environment} · {g.failures}/{g.n} failed (
              {percent(g.failure_rate)})
            </p>
          ))}
          <small>
            Rates cover the shared date range. Other run conditions may differ.
          </small>
        </section>
      ))}
      <details>
        <summary>Outcome timeline · {a.total} observations</summary>
        <small>
          Oldest first. Each row shows the combined outcome for that run.
          Undated observations follow dated ones.
        </small>
        <Paging
          items={m.timeline}
          render={(rows) =>
            rows.map((r) => (
              <p key={r.database_id}>
                Run #{r.database_id} · {r.status} ·{" "}
                {r.timestamp ?? "Time unavailable"} ({r.time_basis})
              </p>
            ))
          }
        />
      </details>
    </div>
  );
}

export function DetectionPanel({ data }: { data: Bundle[] }) {
  const [selection, setSelection] = useState("");
  const options = data.flatMap((b) =>
    Object.entries(b.analysis).map(([name, a]) => ({
      key: JSON.stringify([b.project.id, name]),
      label: b.project.name + " / " + name,
      a,
    })),
  );
  const selected = options.find((o) => o.key === selection) ?? options[0];
  return (
    <section className="panel detection-panel">
      <h2>Test detection statistics</h2>
      {selected ? (
        <>
          <label>
            Test identity{" "}
            <select
              value={selected.key}
              onChange={(e) => setSelection(e.target.value)}
            >
              {options.map((o) => (
                <option value={o.key} key={o.key}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          <Statistics key={selected.key} analysis={selected.a} />
        </>
      ) : (
        <Empty title="No analyzed test histories">
          Import named test results to see detection statistics.
        </Empty>
      )}
    </section>
  );
}
