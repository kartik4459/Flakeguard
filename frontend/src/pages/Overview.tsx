import { useState } from "react";
import {
  Activity,
  ArrowUpRight,
  Boxes,
  Check,
  ChevronRight,
  FileCode2,
  FlaskConical,
  GitFork,
  Layers3,
  ListChecks,
  ScanLine,
  ShieldCheck,
  Upload,
  Waypoints,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { motion, useReducedMotion } from "framer-motion";
import { Link } from "react-router-dom";
import { useWorkspace } from "../workspace";
import { Count, Empty } from "../components";
import type { Bundle, Run, Outcome } from "../types";
import { RunTable } from "./Records";
import { DetectionPanel } from "../Detection";
const colors = {
  PASSED: "#51ccb4",
  FAILED: "#f18591",
  ERROR: "#edb879",
  SKIPPED: "#9e94dd",
};
export function totals(runs: Run[]) {
  const v = { PASSED: 0, FAILED: 0, ERROR: 0, SKIPPED: 0 };
  for (const r of runs) for (const c of r.results) v[c.status]++;
  return v;
}
function Trend({
  items,
  field,
  color = "#57d9c4",
}: {
  items: Record<string, string | number>[];
  field: string;
  color?: string;
}) {
  const reduced = useReducedMotion();
  return (
    <ResponsiveContainer width="100%" height={178}>
      <BarChart
        data={items}
        margin={{ left: 4, right: 14, top: 10, bottom: 14 }}
      >
        <CartesianGrid
          stroke="var(--line)"
          vertical={false}
          strokeDasharray="3 5"
        />
        <XAxis
          dataKey="label"
          label={{
            value: "Recorded day (UTC)",
            position: "insideBottom",
            offset: -11,
          }}
          tick={{ fontSize: 10, fill: "var(--muted)" }}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          allowDecimals={false}
          label={{ value: field, angle: -90, position: "insideLeft" }}
          tick={{ fontSize: 10, fill: "var(--muted)" }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip />
        <Bar
          dataKey={field}
          stroke={color}
          fill={color}
          isAnimationActive={!reduced}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}
export function Charts({
  data,
  extended = false,
}: {
  data: Bundle[];
  extended?: boolean;
}) {
  const [tab, setTab] = useState(false),
    [days, setDays] = useState(30),
    reduced = useReducedMotion(),
    cut = Date.now() - days * 86400000;
  const runs = data.flatMap((b) => b.runs),
    filtered = runs.filter((r) => new Date(r.timestamp).getTime() >= cut),
    counts = totals(filtered);
  const daily = new Map<string, number>(),
    candidates = new Map<string, number>();
  for (const r of filtered) {
    const d = new Date(r.timestamp).toISOString().slice(0, 10);
    daily.set(d, (daily.get(d) || 0) + r.results.length);
  }
  const { min } = useWorkspace();
  for (const b of data) {
    for (const a of Object.values(b.analysis)) {
      let p = false,
        f = false;
      for (const [i, e] of (a.indicators?.timeline ?? []).entries()) {
        p ||= e.status === "PASS";
        f ||= e.status === "FAIL";
        if (i + 1 >= min && p && f) {
          const t = e.timestamp;
          if (t && Date.parse(t) >= cut) {
            const day = new Date(t).toISOString().slice(0, 10);
            candidates.set(day, (candidates.get(day) || 0) + 1);
          }
          break;
        }
      }
    }
  }
  const series = (m: Map<string, number>, key: string) =>
    Array.from(m)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([d, v]) => ({ label: d, [key]: v }));
  const distribution = (Object.keys(counts) as Outcome[]).map((name) => ({
      name,
      value: counts[name],
    })),
    n = filtered.reduce((s, r) => s + r.results.length, 0);
  return (
    <>
      {extended && (
        <div className="chartTabs">
          <button aria-pressed={!tab} onClick={() => setTab(false)}>
            Execution insights
            {!tab && <motion.i layoutId="chart-tab" className="tabLine" />}
          </button>
          <button aria-pressed={tab} onClick={() => setTab(true)}>
            Reliability trends
            {tab && <motion.i layoutId="chart-tab" className="tabLine" />}
          </button>
        </div>
      )}
      {!tab && (
        <div className="chartGrid">
          <section className="panel">
            <div className="panelHead">
              <div>
                <h2>Execution activity</h2>
                <small>Raw case count per recorded UTC day</small>
              </div>
              <select
                aria-label="Chart time range"
                value={days}
                onChange={(e) => setDays(+e.target.value)}
              >
                <option value="7">Last 7 days</option>
                <option value="30">Last 30 days</option>
                <option value="90">Last 90 days</option>
              </select>
            </div>
            {filtered.length ? (
              <Trend items={series(daily, "Executions")} field="Executions" />
            ) : (
              <div className="plotEmpty">
                <Activity />
                <b>No execution activity</b>
                <small>Runs in this period will appear here.</small>
              </div>
            )}
          </section>
          <section className="panel">
            <div className="panelHead">
              <div>
                <h2>Outcome distribution</h2>
                <small>Last {days} days</small>
              </div>
              <ListChecks size={18} />
            </div>
            <div className="outcomes">
              <div className="ring">
                {n > 0 && (
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={distribution}
                        dataKey="value"
                        innerRadius="72%"
                        outerRadius="99%"
                        stroke="none"
                        isAnimationActive={!reduced}
                      >
                        {distribution.map((d) => (
                          <Cell key={d.name} fill={colors[d.name]} />
                        ))}
                      </Pie>
                    </PieChart>
                  </ResponsiveContainer>
                )}
                <div>
                  <b>{n}</b>
                  <small>Results</small>
                </div>
              </div>
              <div className="legend">
                {distribution.map((d) => (
                  <div key={d.name}>
                    <i style={{ background: colors[d.name] }} />
                    {d.name.toLowerCase()}
                    <b>{d.value}</b>
                  </div>
                ))}
              </div>
            </div>
          </section>
        </div>
      )}
      {tab && (
        <div className="chartGrid">
          <section className="panel">
            <h2>New flaky candidates</h2>
            <small>
              First qualifying observation per identity in this period
            </small>
            {candidates.size ? (
              <Trend
                items={series(candidates, "Candidates")}
                field="Candidates"
                color="#ab92eb"
              />
            ) : (
              <Empty title="No new candidates in this period" />
            )}
          </section>
          <section className="panel">
            <h2>Projects and quarantine</h2>
            <small>
              Recorded runs and active quarantine entries by project · all time
            </small>
            {data.length ? (
              <ResponsiveContainer width="100%" height={178}>
                <BarChart
                  data={data.map((b) => ({
                    name: b.project.name,
                    Runs: b.runs.length,
                    Quarantined: b.entries.filter((e) => e.active).length,
                  }))}
                >
                  <XAxis
                    dataKey="name"
                    height={45}
                    label={{ value: "Project", position: "insideBottom" }}
                  />
                  <YAxis
                    allowDecimals={false}
                    label={{
                      value: "Count",
                      angle: -90,
                      position: "insideLeft",
                    }}
                  />
                  <Tooltip />
                  <Legend />
                  <Bar
                    dataKey="Runs"
                    fill="#51ccb4"
                    isAnimationActive={!reduced}
                  />
                  <Bar
                    dataKey="Quarantined"
                    fill="#a696db"
                    isAnimationActive={!reduced}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Empty title="No projects to compare" />
            )}
          </section>
        </div>
      )}
      <DetectionPanel data={data} />
    </>
  );
}
export function Overview({ data }: { data: Bundle[] }) {
  const { setDialog, github } = useWorkspace(),
    runs = data.flatMap((b) => b.runs),
    analyses = data.flatMap((b) => Object.values(b.analysis)),
    counts = totals(runs);
  const total = Object.values(counts).reduce((a, b) => a + b, 0),
    scored = analyses.reduce((n, a) => n + a.passes + a.failures, 0),
    failures = analyses.reduce((n, a) => n + a.failures, 0);
  const metrics = [
    {
      title: "Test executions",
      value: total,
      icon: Activity,
      cls: "mint",
      note: "Individual test results",
    },
    {
      title: "Tests monitored",
      value: analyses.length,
      icon: ScanLine,
      cls: "blue",
      note: "Distinct analyzed identities",
    },
    {
      title: "Flaky candidates",
      value: analyses.filter((a) => a.classification === "FLAKY CANDIDATE")
        .length,
      icon: Waypoints,
      cls: "purple",
      note: "Mixed pass and fail history",
    },
    {
      title: "In quarantine",
      value: data.flatMap((b) => b.entries).filter((e) => e.active).length,
      icon: ShieldCheck,
      cls: "amber",
      note: "Active review entries",
    },
  ];
  return (
    <>
      <div className="scopeStats">
        <span>
          <Boxes />
          {data.length} projects
        </span>
        <span>
          <GitFork />
          {github.data
            ? github.data.repositories.filter((r) =>
                data.some((b) => b.project.id === r.project_id),
              ).length
            : "—"}{" "}
          repositories
        </span>
        <span title="Across displayed tests, failed or errored scored executions divided by all scored executions.">
          <Activity />
          {scored ? ((failures / scored) * 100).toFixed(1) + "%" : "—"} failure
          rate
        </span>
      </div>
      <div className="metrics">
        {metrics.map((m, i) => (
          <motion.div
            className={"metric " + m.cls}
            key={m.title}
            initial={{ opacity: 0.5, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.035 }}
          >
            <div>
              <span>{m.title}</span>
              <m.icon size={17} />
            </div>
            <strong>
              <Count value={m.value} />
            </strong>
            <small>{m.note}</small>
          </motion.div>
        ))}
      </div>
      {!runs.length && (
        <section className="onboard">
          <div className="fileArt" aria-hidden="true">
            <div className="paper rear" />
            <div className="paper">
              <FileCode2 />
              <i />
              <i />
              <span>XML</span>
            </div>
            <b>
              <Check size={13} />
            </b>
          </div>
          <div>
            <h2>Bring your test results into view</h2>
            <p>
              Import a JUnit XML report to track executions and uncover flaky
              tests.
            </p>
          </div>
          <button onClick={() => setDialog(data.length ? "import" : "project")}>
            {data.length ? <Upload size={15} /> : <Layers3 size={15} />}{" "}
            {data.length ? "Import report" : "Create project"}
            <ChevronRight size={14} />
          </button>
        </section>
      )}
      <Charts data={data} extended />
      <section className="panel">
        <div className="panelHead">
          <div className="headingIcon">
            <FlaskConical size={18} />
            <h2>Recent runs</h2>
          </div>
          <Link className="textLink" to="/runs">
            View runs <ArrowUpRight size={14} />
          </Link>
        </div>
        <RunTable data={data} limit={5} />
      </section>
    </>
  );
}
