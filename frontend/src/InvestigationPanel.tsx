import { useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, post } from "./api";
import { date, ErrorBox } from "./components";

type Header = { id: number; created_at: string };
type History = { enabled: boolean; items: Header[]; has_more: boolean };
type Report = {
  summary: string;
  pattern: string;
  evidence: string[];
  hypotheses: { explanation: string; evidence_ids: number[]; possible_fix: string | null }[];
  confidence: "Low" | "Medium" | "High";
  confidence_reason: string;
  debugging_steps: string[];
  missing_information: string[];
  insufficient: boolean;
  model: string | null;
};
type Saved = Header & { report: Report };

function ReportView({ saved }: { saved: Saved }) {
  const r = saved.report;
  return (
    <article className="investigation-report">
      <header>
        <h4>Investigation #{saved.id}</h4>
        <small>{date(saved.created_at)} · {r.model || "Local evidence review"}</small>
      </header>
      {r.insufficient && <strong>Insufficient evidence</strong>}
      <p>{r.summary}</p>
      <h4>Observed failure pattern</h4>
      <p>{r.pattern}</p>
      <details>
        <summary>Supporting evidence ({r.evidence.length})</summary>
        <ol>{r.evidence.map((fact, i) => <li key={i}>{fact}</li>)}</ol>
      </details>
      <h4>Potential root causes</h4>
      {r.hypotheses.length === 0 && <p>The available evidence supports no specific hypothesis.</p>}
      {r.hypotheses.map((h, i) => (
        <div className="evidence" key={i}>
          <b>Hypothesis {i + 1}</b>
          <p>{h.explanation}</p>
          <small>Supporting evidence · {h.evidence_ids.map(id => "#" + id).join(", ")}</small>
          {h.possible_fix && <p><b>Possible code change</b> · {h.possible_fix}</p>}
        </div>
      ))}
      <h4><span className="investigation-confidence">{r.confidence} confidence</span></h4>
      <p>{r.confidence_reason}</p>
      <h4>Recommended debugging steps</h4>
      <ol>{r.debugging_steps.map((step, i) => <li key={i}>{step}</li>)}</ol>
      <h4>Missing information</h4>
      {r.missing_information.length
        ? <ul>{r.missing_information.map((item, i) => <li key={i}>{item}</li>)}</ul>
        : <p>No additional information identified in this review.</p>}
    </article>
  );
}

export function InvestigationPanel({ projectId, identity, minRuns }: {
  projectId: number; identity: string; minRuns: number;
}) {
  const cache = useQueryClient();
  const [selected, setSelected] = useState<number>();
  const path = "/projects/" + projectId + "/investigations";
  const query = "?identity=" + encodeURIComponent(identity);
  const historyKey = ["investigation-history", projectId, identity];
  const reportKey = (id?: number) => ["investigation", projectId, identity, id];
  const history = useInfiniteQuery({
    queryKey: historyKey,
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api<History>(path + query + (pageParam ? "&before=" + pageParam : "")),
    getNextPageParam: page => page.has_more ? page.items.at(-1)?.id : undefined,
  });
  const items = history.data?.pages.flatMap(page => page.items) ?? [];
  const id = selected ?? items[0]?.id;
  const saved = useQuery({
    queryKey: reportKey(id),
    queryFn: () => api<Saved>(path + "/" + id + query),
    enabled: id !== undefined,
  });
  const create = useMutation({
    mutationFn: () => post<Saved>(path, { identity, min_runs: minRuns }),
    retry: false,
    onSuccess: result => {
      cache.setQueryData(reportKey(result.id), result);
      setSelected(result.id);
      void cache.invalidateQueries({ queryKey: historyKey });
    },
  });
  const enabled = history.data?.pages[0].enabled;
  return (
    <section className="investigation" aria-label="Failure investigation">
      <h3>Failure investigation</h3>
      {enabled === false
        ? <p>Configure the AI provider and its API key on the backend to enable new investigations.</p>
        : <p>Send this test’s metrics and redacted JUnit excerpts to the configured AI provider for developer review.</p>}
      <button className="primary" disabled={!enabled || create.isPending} onClick={() => create.mutate()}>
        Investigate with AI
      </button>
      {create.isPending && <p role="status">Investigating the recorded failure evidence…</p>}
      {create.error && <ErrorBox error={create.error} />}
      {history.isPending && <p role="status">Loading saved investigations…</p>}
      {history.error && <ErrorBox error={history.error} retry={() => void history.refetch()} />}
      {items.length > 0 && (
        <label>Saved investigations
          <select value={id} onChange={e => setSelected(Number(e.target.value))}>
            {items.map(item => <option key={item.id} value={item.id}>
              #{item.id} · {date(item.created_at)}
            </option>)}
          </select>
        </label>
      )}
      {history.hasNextPage && <button disabled={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>
        Load older investigations
      </button>}
      {id !== undefined && saved.isPending && <p role="status">Loading investigation…</p>}
      {saved.error && <ErrorBox error={saved.error} retry={() => void saved.refetch()} />}
      {saved.data && <ReportView saved={saved.data} />}
    </section>
  );
}
