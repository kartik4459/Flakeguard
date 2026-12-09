import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { percent, rateHelp, scoreHelp, Statistics } from "../Detection";
import { InvestigationPanel } from "../InvestigationPanel";
import { Search, ArrowUpRight, Shield } from "lucide-react";
import { api, post } from "../api";
import {
  date,
  Empty,
  ErrorBox,
  Modal,
  Paging,
  Pill,
  useAction,
  Loading,
} from "../components";
import type { Analysis, Bundle, Entry, Run, Result } from "../types";
import { useWorkspace } from "../workspace";
export function Filter({
  value,
  set,
  label = "Search records",
}: {
  value: string;
  set: (s: string) => void;
  label?: string;
}) {
  return (
    <label className="filter">
      <Search size={15} />
      <input
        aria-label={label}
        placeholder={label}
        value={value}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  );
}
function Evidence({ c }: { c: Result }) {
  return (
    <article className="evidence">
      <div>
        <b>{c.name}</b>
        <Pill value={c.status} />
      </div>
      <small>
        {c.duration == null ? "Duration unavailable" : c.duration + " s"}
      </small>
      {c.failure_message && <p>{c.failure_message}</p>}
      {c.error_message && <p>{c.error_message}</p>}
      {c.failure_detail && <pre>{c.failure_detail}</pre>}
      {c.error_detail && <pre>{c.error_detail}</pre>}
    </article>
  );
}
export function RunTable({
  data,
  limit,
  query = "",
}: {
  data: Bundle[];
  limit?: number;
  query?: string;
}) {
  const [selected, set] = useState<Run | null>(null);
  const rows = data
    .flatMap((b) =>
      b.runs.map((r) => ({
        r,
        b,
        s: b.sources.filter((s) => s.report_id === r.report_id),
      })),
    )
    .sort(
      (a, b) =>
        Date.parse(b.r.timestamp) - Date.parse(a.r.timestamp) ||
        b.r.id - a.r.id,
    )
    .filter(({ r, b, s }) =>
      [
        r.id,
        b.project.name,
        ...s.flatMap((x) => [
          x.repository.name,
          x.run.name,
          x.run.head_branch,
          x.run.head_sha,
        ]),
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
    );
  return (
    <>
      {!rows.length ? (
        <Empty title="No runs to display">
          Imported reports and synced workflows appear here.
        </Empty>
      ) : (
        <Paging
          items={limit ? rows.slice(0, limit) : rows}
          render={(page) => (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Run",
                      "Project",
                      "Workflow / branch",
                      "Observed",
                      "Results",
                      "Pass",
                      "Fail¹",
                      "Skip",
                      "Import",
                    ].map((x) => (
                      <th key={x}>{x}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {page.map(({ r, b, s }) => (
                    <tr key={r.id}>
                      <td>
                        <button className="link" onClick={() => set(r)}>
                          #{r.id} ↗
                        </button>
                      </td>
                      <td>{b.project.name}</td>
                      <td>
                        {s.length
                          ? s
                              .map((x) =>
                                [
                                  x.repository.name,
                                  x.run.name,
                                  x.run.head_branch,
                                  x.run.head_sha?.slice(0, 7),
                                ]
                                  .filter(Boolean)
                                  .join(" / "),
                              )
                              .join(", ")
                          : "Local report"}
                      </td>
                      <td>{date(r.timestamp)}</td>
                      <td>{r.results.length}</td>
                      <td>
                        {r.results.filter((c) => c.status === "PASSED").length}
                      </td>
                      <td>
                        {
                          r.results.filter((c) =>
                            ["FAILED", "ERROR"].includes(c.status),
                          ).length
                        }
                      </td>
                      <td>
                        {r.results.filter((c) => c.status === "SKIPPED").length}
                      </td>
                      <td>
                        <Pill value={r.legacy_id ? "Migrated" : "Imported"} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <small>¹ Includes execution errors.</small>
            </div>
          )}
        />
      )}
      {selected && (
        <Modal title={"Run #" + selected.id} close={() => set(null)}>
          <p>
            {date(selected.timestamp)} · {selected.results.length} results
          </p>
          <Paging
            items={selected.results}
            render={(rows) => rows.map((c, i) => <Evidence c={c} key={i} />)}
          />
        </Modal>
      )}
    </>
  );
}
export function Runs({ data }: { data: Bundle[] }) {
  const [q, set] = useState("");
  return (
    <section className="panel">
      <Filter value={q} set={set} label="Search runs" />
      <RunTable data={data} query={q} />
    </section>
  );
}
type TestRow = { id: string; b: Bundle; a: Analysis };
function Decision({
  title,
  path,
  body,
  close,
}: {
  title: string;
  path: string;
  body: object;
  close: () => void;
}) {
  const act = useAction(),
    [reason, setReason] = useState(""),
    [confirmed, setConfirmed] = useState(false);
  return (
    <Modal title={title} close={close}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          act.mutate(async () => {
            await post(path, { ...body, reason, confirm: confirmed });
            close();
            return title + " recorded.";
          });
        }}
      >
        <label>
          Reason
          <textarea
            required
            maxLength={2000}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
          />
          I confirm this review decision.
        </label>
        <small>Original failures remain visible.</small>
        {act.error && <ErrorBox error={act.error} />}
        <button
          className="primary"
          disabled={!confirmed || !reason.trim() || act.isPending}
        >
          Confirm {title.toLowerCase()}
        </button>
      </form>
    </Modal>
  );
}
function TestDetail({ row, close }: { row: TestRow; close: () => void }) {
  const { min } = useWorkspace(),
    [confirm, set] = useState(false);
  const history = row.b.runs.flatMap((r) =>
    r.results.filter((c) => c.identity === row.id).map((c) => ({ r, c })),
  );
  return (
    <Modal title={row.id} close={close}>
      <p>
        {row.b.project.name} · <Pill value={row.a.classification} />
      </p>
      <div className="facts">
        <span>{row.a.passes} pass</span>
        <span>{row.a.failures} fail</span>
        <span>{row.a.skips} skipped</span>
      </div>
      <div
        className="distributionBar"
        aria-label="Observed outcome distribution"
      >
        {[row.a.passes, row.a.failures, row.a.skips].map(
          (n, i) =>
            n > 0 && (
              <i
                key={i}
                style={{
                  flex: n,
                  background: ["#51ccb4", "#f18591", "#9e94dd"][i],
                }}
              />
            ),
        )}
      </div>
      <InvestigationPanel key={JSON.stringify([row.b.project.id, row.id])}
        projectId={row.b.project.id} identity={row.id} minRuns={min} />
      <Statistics analysis={row.a} />
      {row.a.classification === "FLAKY CANDIDATE" &&
        !row.b.entries.some((e) => e.active && e.identity === row.id) && (
          <button onClick={() => set(true)}>
            <Shield size={15} />
            Quarantine test
          </button>
        )}
      <h3>Original case records</h3>
      <small>Most recently added first, including incomplete runs.</small>
      <Paging
        items={[...history].reverse()}
        render={(items) =>
          items.map(({ r, c }, i) => (
            <div key={i}>
              <small>
                Run #{r.id} · {date(r.timestamp)}
              </small>
              <Evidence c={c} />
            </div>
          ))
        }
      />
      {confirm && (
        <Decision
          title="Quarantine"
          path={"/projects/" + row.b.project.id + "/quarantine"}
          body={{ identity: row.id, min_runs: min }}
          close={() => {
            set(false);
            close();
          }}
        />
      )}
    </Modal>
  );
}
export function Tests({
  data,
  allCases = false,
}: {
  data: Bundle[];
  allCases?: boolean;
}) {
  const [params] = useSearchParams();
  const { min, setMin } = useWorkspace(),
    [q, set] = useState(() => params.get("test") || ""),
    [classification, filter] = useState(allCases ? "all" : "FLAKY CANDIDATE"),
    [sort, order] = useState("score"),
    [detail, open] = useState<TestRow | null>(null);
  const rows = data
    .flatMap((b) => Object.entries(b.analysis).map(([id, a]) => ({ id, a, b })))
    .filter(
      (x) =>
        x.id.toLowerCase().includes(q.toLowerCase()) &&
        (classification === "all" || x.a.classification === classification),
    )
    .sort((x, y) =>
      sort === "score"
        ? (y.a.score ?? -1) - (x.a.score ?? -1)
        : sort === "total"
          ? y.a.total - x.a.total
          : x.id.localeCompare(y.id),
    );
  return (
    <section className="panel">
      <div className="tools">
        <Filter value={q} set={set} label="Search test identities" />
        <select
          aria-label="Classification"
          value={classification}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="all">All classifications</option>
          {[
            "FLAKY CANDIDATE",
            "INSUFFICIENT HISTORY",
            "CONSISTENTLY PASSING",
            "CONSISTENTLY FAILING",
            "SKIPPED ONLY",
          ].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <select
          aria-label="Sort tests"
          value={sort}
          onChange={(e) => order(e.target.value)}
        >
          <option value="score">Highest score</option>
          <option value="total">Most executions</option>
          <option value="name">Test name</option>
        </select>
        <label>
          Minimum runs{" "}
          <input
            type="number"
            min={2}
            value={min}
            onChange={(e) => setMin(+e.target.value)}
          />
        </label>
      </div>
      {rows.length ? (
        <Paging
          items={rows}
          render={(list) => (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Test identity",
                      "Project / repository",
                      "Runs",
                      "Pass",
                      "Fail",
                      "Scored",
                      "Skipped",
                      "Failure rate",
                      "Inconsistency score",
                      "Classification",
                      "Last result",
                    ].map((s) => (
                      <th key={s}>{s}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {list.map((x) => {
                    const receipts = new Set(
                      x.b.runs
                        .filter((r) =>
                          r.results.some((c) => c.identity === x.id),
                        )
                        .map((r) => r.report_id),
                    );
                    return (
                      <tr key={x.b.project.id + x.id}>
                        <td>
                          <button className="link" onClick={() => open(x)}>
                            {x.id}
                          </button>
                        </td>
                        <td>
                          {x.b.project.name} /{" "}
                          {[
                            ...new Set(
                              x.b.sources
                                .filter((s) => receipts.has(s.report_id))
                                .map((s) => s.repository.name),
                            ),
                          ].join(", ") || "Local"}
                        </td>
                        <td>{x.a.total}</td>
                        <td>{x.a.passes}</td>
                        <td>{x.a.failures}</td>
                        <td>{x.a.passes + x.a.failures}</td>
                        <td>{x.a.skips}</td>
                        <td title={rateHelp}>
                          {percent(x.a.indicators?.failure_rate)}
                        </td>
                        <td title={scoreHelp}>
                          {x.a.score == null ? "—" : x.a.score.toFixed(1) + "%"}
                        </td>
                        <td>
                          <Pill value={x.a.classification} />
                        </td>
                        <td>
                          {x.a.indicators?.timeline
                            .filter((r) => r.timestamp)
                            .at(-1)?.status ?? "Unavailable"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        />
      ) : (
        <Empty title="No matching tests">
          Change the filters or import more observations.
        </Empty>
      )}
      {detail && <TestDetail row={detail} close={() => open(null)} />}
    </section>
  );
}
function QuarantineDetail({
  entry,
  close,
}: {
  entry: Entry;
  close: () => void;
}) {
  const path = "/projects/" + entry.project_id + "/quarantine/" + entry.id,
    [restore, set] = useState(false);
  const recovery = useQuery({
    queryKey: ["recovery", entry.project_id, entry.id],
    queryFn: () =>
      api<{
        current: Analysis;
        recommendation: string;
        rule: string;
        observations: {
          run_id: number;
          results: {
            status: string;
            failure: string | null;
            error: string | null;
          }[];
        }[];
      }>(path + "/recovery"),
  });
  return (
    <Modal title={entry.identity} close={close}>
      <p>{entry.notice}</p>
      {entry.events.map((ev, i) => (
        <article key={i} className="evidence">
          <b>
            {ev.action} · {date(ev.timestamp)}
          </b>
          <p>{ev.reason}</p>
          <small>
            {ev.actor} · {ev.evidence.summary.total} observations ·{" "}
            {ev.evidence.summary.failures} failed
          </small>
        </article>
      ))}
      {recovery.isPending ? (
        <Loading />
      ) : recovery.error ? (
        <ErrorBox error={recovery.error} />
      ) : (
        <>
          <h3>{recovery.data.recommendation}</h3>
          <p>{recovery.data.rule}</p>
          <div className="facts">
            {recovery.data.current.passes} passes ·{" "}
            {recovery.data.current.failures} failures ·{" "}
            {recovery.data.current.skips} skips
          </div>
          <details>
            <summary>Underlying observations</summary>
            {recovery.data.observations.map((r) => (
              <p key={r.run_id}>
                Run #{r.run_id} ·{" "}
                {r.results
                  .map((c) =>
                    [c.status, c.failure, c.error].filter(Boolean).join(" "),
                  )
                  .join(", ")}
              </p>
            ))}
          </details>
        </>
      )}
      {entry.active && <button onClick={() => set(true)}>Restore test</button>}
      {restore && (
        <Decision
          title="Restoration"
          path={path + "/restore"}
          body={{}}
          close={() => {
            set(false);
            close();
          }}
        />
      )}
    </Modal>
  );
}
export function Quarantine({ data }: { data: Bundle[] }) {
  const [history, set] = useState(false),
    [entry, open] = useState<Entry | null>(null),
    rows = data.flatMap((b) =>
      b.entries.filter((e) => history || e.active).map((e) => ({ e, b })),
    );
  return (
    <section className="panel">
      <div className="panelHead">
        <h2>Review registry</h2>
        <label className="check">
          <input
            type="checkbox"
            checked={history}
            onChange={(e) => set(e.target.checked)}
          />
          Include restored
        </label>
      </div>
      {rows.length ? (
        <Paging
          items={rows}
          render={(items) =>
            items.map(({ e, b }) => (
              <button className="listRow" key={e.id} onClick={() => open(e)}>
                <Shield />
                <span>
                  <b>{e.identity}</b>
                  <small>
                    {b.project.name} · {e.events[0].reason} ·{" "}
                    {date(e.events[0].timestamp)}
                  </small>
                </span>
                <Pill value={e.active ? "Quarantined" : "Restored"} />
                <ArrowUpRight size={15} />
              </button>
            ))
          }
        />
      ) : (
        <Empty title="No quarantine entries">
          Confirmed review decisions will appear here.
        </Empty>
      )}
      {entry && <QuarantineDetail entry={entry} close={() => open(null)} />}
    </section>
  );
}
