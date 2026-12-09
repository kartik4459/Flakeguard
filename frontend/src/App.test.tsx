import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import { Statistics } from "./Detection";
import type { Entry, Run, Project, Analysis } from "./types";
let projects: Project[],
  runs: Run[],
  entries: Entry[],
  analysis: Record<string, Analysis>,
  connected: boolean;
let decisions: unknown[];
const summary: Analysis = {
  total: 10,
  passes: 8,
  failures: 2,
  skips: 0,
  score: 20,
  classification: "FLAKY CANDIDATE",
  evidence: [{ run_id: "report-2", status: "FAIL" }],
};
function seed() {
  projects = [{ id: 1, name: "Sample suite" }];
  analysis = { "suite::check": summary };
  runs = [
    {
      id: 2,
      report_id: 2,
      legacy_id: null,
      project_id: 1,
      exit_code: null,
      timestamp: "2026-01-01T10:00:00Z",
      results: [
        {
          name: "check",
          identity: "suite::check",
          status: "FAILED",
          duration: 0.1,
          failure_message: "expected 7",
          failure_detail: null,
          error_message: null,
          error_detail: null,
        },
      ],
    },
  ];
}
function mockApi(input: RequestInfo | URL, init?: RequestInit) {
  const u = new URL(String(input), "http://localhost"),
    path = u.pathname.replace("/api", ""),
    body = typeof init?.body === "string" ? JSON.parse(init.body) : {};
  let data: unknown;
  if (path === "/health") data = { status: "ok" };
  else if (path === "/projects" && init?.method === "POST") {
    const p = { id: 1, name: body.name };
    projects = [p];
    data = p;
  } else if (path === "/projects") data = projects;
  else if (path === "/github/status")
    data = { connected, authenticated: false, login: null, repositories: [] };
  else if (path === "/github/connect") {
    connected = true;
    data = { connected };
  } else if (path.endsWith("/runs")) data = runs;
  else if (path.endsWith("/investigations")) data = { enabled: false, items: [], has_more: false };
  else if (path.endsWith("/analysis")) data = analysis;
  else if (path.endsWith("/sources")) data = [];
  else if (path.endsWith("/quarantine") && init?.method === "POST") {
    decisions.push(body);
    entries = [
      {
        id: 3,
        project_id: 1,
        identity: body.identity,
        active: true,
        notice: "Failures remain visible.",
        events: [
          {
            action: "quarantined",
            actor: "local user",
            reason: body.reason,
            timestamp: "2026-01-02",
            evidence: { summary, observations: [] },
          },
        ],
      },
    ];
    data = entries[0];
  } else if (path.endsWith("/quarantine")) data = entries;
  else if (path.endsWith("/recovery"))
    data = {
      current: summary,
      recommendation: "INSUFFICIENT EVIDENCE",
      rule: "Post-decision window",
      observations: [],
    };
  else if (path.endsWith("/restore")) {
    decisions.push(body);
    entries = entries.map((e) => ({ ...e, active: false }));
    data = entries[0];
  } else throw Error("Unexpected route " + path);
  return Promise.resolve(
    new Response(JSON.stringify(data), {
      headers: { "Content-Type": "application/json" },
    }),
  );
}
function open(path = "/") {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <MemoryRouter
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
        initialEntries={[path]}
      >
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  projects = [];
  runs = [];
  entries = [];
  analysis = {};
  connected = false;
  decisions = [];
  // Give each test in-memory Web Storage, including on Node without a localStorage file.
  vi.stubGlobal("localStorage", window.sessionStorage);
  localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(mockApi));
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
describe("workspace", () => {
  it("recovers the default threshold from an invalid saved preference", async () => {
    localStorage.setItem("fg-min", "Infinity");
    open("/settings");
    const minimum = await screen.findByRole("spinbutton", { name: "Minimum observations" });
    expect((minimum as HTMLInputElement).value).toBe("10");
  });
  it("loads then shows empty evidence and zero outcomes", async () => {
    open();
    expect(screen.getByLabelText("Loading workspace")).toBeTruthy();
    expect(await screen.findByText("No execution activity")).toBeTruthy();
    expect(screen.getByText("No runs to display")).toBeTruthy();
    expect(screen.getByText("No analyzed test histories")).toBeTruthy();
  });
  it("shows a skipped-only history and withholds unsupported estimates on analytics", async () => {
    seed();
    runs[0].results[0] = {
      ...runs[0].results[0],
      status: "SKIPPED",
      failure_message: null,
      duration: null,
    };
    analysis = {
      "suite::check": {
        total: 1,
        passes: 0,
        failures: 0,
        skips: 1,
        scored_runs: 0,
        score: null,
        classification: "INSUFFICIENT HISTORY",
        evidence: [{ run_id: "report-2", status: "SKIPPED" }],
        indicators: {
          failure_rate: null,
          wilson95: null,
          sequence: null,
          environment_comparisons: [],
          comparison: {
            reason:
              "Requires at least five recent and five earlier scored executions.",
          },
          duration: {
            n: 0,
            median_seconds: null,
            min_seconds: null,
            max_seconds: null,
          },
          timeline: [
            {
              database_id: 2,
              run_id: "report-2",
              status: "SKIPPED",
              timestamp: runs[0].timestamp,
              time_basis: "receipt",
              duration_seconds: null,
            },
          ],
        },
      },
    };
    open("/analytics");
    expect(
      await screen.findByText("Unavailable · no scored executions"),
    ).toBeTruthy();
    expect(screen.getByText(/Available sample · 0 scored/)).toBeTruthy();
    expect(screen.getByText(/No valid scored durations/)).toBeTruthy();
    expect(
      screen.getByText(/Duration change needs comparable windows/),
    ).toBeTruthy();
    expect(screen.queryByText("Recorded environments")).toBeNull();
    expect(
      screen.queryByRole("figure", {
        name: "Median duration by observation window",
      }),
    ).toBeNull();
    await userEvent.click(
      screen.getByText("Outcome timeline · 1 observations"),
    );
    expect(screen.getByText(/Run #2 · SKIPPED/)).toBeTruthy();
  });
  it("renders comparable window sizes, rates and measured duration change", () => {
    const oldTimes = {
      n: 5,
      median_seconds: 2,
      min_seconds: 2,
      max_seconds: 2,
    };
    const newTimes = {
      n: 5,
      median_seconds: 3,
      min_seconds: 3,
      max_seconds: 3,
    };
    const timeline = Array.from({ length: 10 }, (_, i) => ({
      database_id: i + 1,
      run_id: String(i + 1),
      status: i >= 8 ? "FAIL" : "PASS",
      time_basis: "execution" as const,
      timestamp: new Date(Date.UTC(2025, 0, i + 1)).toISOString(),
      duration_seconds: i < 5 ? 2 : 3,
    }));
    render(
      <Statistics
        analysis={{
          ...summary,
          indicators: {
            failure_rate: 0.2,
            wilson95: { lower: 0.05668, upper: 0.50984 },
            timeline,
            sequence: {
              pairs: 9,
              transitions: 1,
              current_failure_streak: 2,
              longest_failure_streak: 2,
            },
            duration: {
              n: 10,
              median_seconds: 2.5,
              min_seconds: 2,
              max_seconds: 3,
            },
            comparison: {
              reason: null,
              recent: { n: 5, failures: 2, failure_rate: 0.4 },
              historical: { n: 5, failures: 0, failure_rate: 0 },
              difference_pp: 40,
              trend: "Higher recent failure rate",
              recent_duration: newTimes,
              historical_duration: oldTimes,
              median_change_seconds: 1,
            },
            environment_comparisons: [],
          },
        }}
      />,
    );
    expect(
      screen.getByText(/Recent 2\/5 failed \(40.0%\). Earlier 0\/5/),
    ).toBeTruthy();
    expect(
      screen.getByText(/40.0 percentage points in execution order/),
    ).toBeTruthy();
    expect(
      screen.getByRole("figure", {
        name: "Median duration by observation window",
      }),
    ).toBeTruthy();
    expect(screen.getByText(/Median duration change 1 s/)).toBeTruthy();
  });
  it("surfaces API failures", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify({ detail: "Workspace unavailable" }), {
            status: 503,
          }),
      ),
    );
    open();
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Workspace unavailable",
    );
  });
  it("creates and opens a project, then lists it", async () => {
    const user = userEvent.setup();
    open("/projects");
    await user.click(
      await screen.findByRole("button", { name: "New project" }),
    );
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Project name"), "Payments");
    await user.click(
      within(dialog).getByRole("button", { name: "Create project" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Payments" }),
    ).toBeTruthy();
    await user.click(screen.getByRole("link", { name: "Projects" }));
    expect(await screen.findByRole("link", { name: /Payments/ })).toBeTruthy();
  });
  it("supports navigation, public connection state and theme", async () => {
    const user = userEvent.setup();
    open();
    await user.click(screen.getByRole("link", { name: "Integrations" }));
    await user.click(
      await screen.findByRole("button", { name: "Use public access" }),
    );
    expect(
      await screen.findByText("Public repository access is enabled."),
    ).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Toggle theme" }));
    expect(document.documentElement.dataset.theme).toBe("light");
  });
  it("filters test rows, opens evidence, and requires confirmation for both decisions", async () => {
    seed();
    const user = userEvent.setup();
    open("/flaky");
    const search = await screen.findByRole("textbox", {
      name: "Search test identities",
    });
    await user.type(search, "missing");
    expect(screen.getByText("No matching tests")).toBeTruthy();
    await user.clear(search);
    await user.click(screen.getByRole("button", { name: "suite::check" }));
    expect(screen.getByText("expected 7")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Quarantine test" }));
    let dialog = screen.getByRole("dialog", { name: "Quarantine" });
    await user.type(within(dialog).getByLabelText("Reason"), "Mixed results");
    const confirm = within(dialog).getByRole("button", {
      name: "Confirm quarantine",
    }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    await user.click(within(dialog).getByRole("checkbox"));
    await user.click(confirm);
    await user.click(screen.getByRole("link", { name: "Quarantine" }));
    await user.click(
      await screen.findByRole("button", { name: /suite::check/ }),
    );
    expect(await screen.findByText("INSUFFICIENT EVIDENCE")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Restore test" }));
    dialog = screen.getByRole("dialog", { name: "Restoration" });
    await user.type(within(dialog).getByLabelText("Reason"), "Reviewed");
    const restore = within(dialog).getByRole("button", {
      name: "Confirm restoration",
    }) as HTMLButtonElement;
    expect(restore.disabled).toBe(true);
    await user.click(within(dialog).getByRole("checkbox"));
    await user.click(restore);
    expect(await screen.findByText("No quarantine entries")).toBeTruthy();
    expect(decisions).toEqual([
      {
        identity: "suite::check",
        min_runs: 10,
        reason: "Mixed results",
        confirm: true,
      },
      { reason: "Reviewed", confirm: true },
    ]);
  });
});
