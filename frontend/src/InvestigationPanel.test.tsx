import { afterEach, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { InvestigationPanel } from "./InvestigationPanel";

const header = { id: 3, created_at: "2026-01-01T00:00:00Z" };
const snapshot = {
  ...header,
  report: {
    summary: "A single failure has no diagnostic.", pattern: "One failure.",
    evidence: ["Run #9 failed."], hypotheses: [], confidence: "Low",
    confidence_reason: "The assertion details are missing.",
    debugging_steps: ["Capture the assertion."], missing_information: ["JUnit trace."],
    insufficient: true, model: null,
  },
};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <InvestigationPanel projectId={7} identity="suite::case[a&b]" minRuns={3} />
    </QueryClientProvider>,
  );
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("opens the saved snapshot even with AI disabled", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const request = new URL(url);
    expect(request.searchParams.get("identity")).toBe("suite::case[a&b]");
    return request.pathname.endsWith("/3") ? json(snapshot)
      : json({ enabled: false, items: [header], has_more: false });
  }));
  mount();
  expect(await screen.findByText("Insufficient evidence")).toBeTruthy();
  expect(screen.getByText("Low confidence")).toBeTruthy();
  expect((screen.getByRole("button", { name: "Investigate with AI" }) as HTMLButtonElement).disabled).toBe(true);
  await userEvent.click(screen.getByText("Supporting evidence (1)"));
  expect(screen.getByText("Run #9 failed.")).toBeTruthy();
});

it("recovers from a provider error and displays the new report and its cited hypothesis", async () => {
  let attempts = 0;
  let finish: (value: Response) => void = () => {};
  const successful = { ...snapshot, report: { ...snapshot.report, insufficient: false,
    summary: "A fixture dependency needs review.", model: "fixture-model",
    hypotheses: [{ explanation: "The fixture may be stale.", evidence_ids: [1], possible_fix: "Reset the fixture." }],
  } };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    expect(new URL(url).pathname).toContain("/projects/7/investigations");
    if (init.method === "POST") {
      expect(JSON.parse(String(init.body))).toEqual({ identity: "suite::case[a&b]", min_runs: 3 });
      if (!attempts++) return json({ detail: "Provider rate limited." }, 429);
      return new Promise<Response>(resolve => { finish = resolve; });
    }
    if (new URL(url).pathname.endsWith("/3")) return json(successful);
    return json({ enabled: true, items: attempts === 2 ? [header] : [], has_more: false });
  }));
  mount();
  await screen.findByText(/Send this test/);
  const action = screen.getByRole("button", { name: "Investigate with AI" }) as HTMLButtonElement;
  await waitFor(() => expect(action.disabled).toBe(false));
  await userEvent.click(action);
  expect(await screen.findByRole("alert")).toHaveProperty("textContent", expect.stringContaining("Provider rate limited."));
  await userEvent.click(action);
  expect(await screen.findByText("Investigating the recorded failure evidence…")).toBeTruthy();
  expect(action.disabled).toBe(true);
  await act(async () => finish(json(successful, 201)));
  expect(await screen.findByText("The fixture may be stale.")).toBeTruthy();
  expect(screen.getByText("Supporting evidence · #1")).toBeTruthy();
  expect(await screen.findByLabelText("Saved investigations")).toBeTruthy();
});
