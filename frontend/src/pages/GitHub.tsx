import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Github, GitFork, Plug, RefreshCw, Unplug } from "lucide-react";
import { api, post } from "../api";
import {
  date,
  Empty,
  ErrorBox,
  Loading,
  Modal,
  Pill,
  useAction,
} from "../components";
import { useWorkspace } from "../workspace";
import type { Artifact, Repo, Sync, Workflow } from "../types";
function Pager({
  page,
  set,
  more,
}: {
  page: number;
  set: (p: number) => void;
  more?: boolean;
}) {
  return (
    <div className="pager">
      <button disabled={page === 1} onClick={() => set(page - 1)}>
        Previous
      </button>
      Page {page}
      <button disabled={!more} onClick={() => set(page + 1)}>
        Next
      </button>
    </div>
  );
}
export function Integrations() {
  const { github } = useWorkspace(),
    act = useAction(),
    [mode, set] = useState<"auth" | "disconnect" | null>(null),
    token = useRef<HTMLInputElement>(null);
  return (
    <section className="panel">
      <div className="panelHead">
        <div className="headingIcon">
          <Github />
          <h2>GitHub Actions</h2>
        </div>
        {github.data && (
          <Pill
            value={
              github.data.authenticated
                ? "Authenticated"
                : github.data.connected
                  ? "Public mode"
                  : "Disconnected"
            }
          />
        )}
      </div>
      {github.isPending ? (
        <Loading />
      ) : github.error ? (
        <ErrorBox error={github.error} retry={github.refetch} />
      ) : (
        <>
          <p>
            {github.data.authenticated
              ? "Authenticated as " + github.data.login
              : github.data.connected
                ? "Public repository access is enabled."
                : "Connect GitHub to browse workflows and import their JUnit artifacts."}
          </p>
          <div className="tools">
            {github.data.connected ? (
              <button onClick={() => set("disconnect")}>
                <Unplug size={15} />
                Disconnect GitHub
              </button>
            ) : (
              <>
                <button className="primary" onClick={() => set("auth")}>
                  <Plug size={15} />
                  Connect with token
                </button>
                <button
                  disabled={act.isPending}
                  onClick={() =>
                    act.mutate(async () => {
                      await post("/github/connect");
                      return "Public access enabled.";
                    })
                  }
                >
                  Use public access
                </button>
              </>
            )}
          </div>
        </>
      )}
      {act.error && <ErrorBox error={act.error} />}
      {mode && (
        <Modal
          title={mode === "auth" ? "Connect GitHub" : "Disconnect GitHub?"}
          close={() => set(null)}
        >
          {mode === "auth" ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                act.mutate(async () => {
                  const secret = token.current?.value.trim();
                  if (!secret) throw Error("Enter a token.");
                  if (token.current) token.current.value = "";
                  await api("/github/connect", {
                    method: "POST",
                    headers: { Authorization: "Bearer " + secret },
                  });
                  set(null);
                  return "GitHub verified the credential.";
                });
              }}
            >
              <label>
                Fine-grained personal access token
                <input
                  ref={token}
                  type="password"
                  autoComplete="off"
                  required
                />
              </label>
              <small>
                Use Metadata read and Actions read. Configure
                FLAKEGUARD_FERNET_KEY on the backend first.
              </small>
              <button disabled={act.isPending}>Verify and connect</button>
            </form>
          ) : (
            <>
              <p>
                This removes the saved credential and repository links. Imported
                evidence stays in the project.
              </p>
              <button
                disabled={act.isPending}
                onClick={() =>
                  act.mutate(async () => {
                    await api("/github/disconnect", { method: "DELETE" });
                    set(null);
                    return "GitHub disconnected.";
                  })
                }
              >
                Confirm disconnect
              </button>
            </>
          )}
          {act.error && <ErrorBox error={act.error} />}
        </Modal>
      )}
    </section>
  );
}
function Workflows({ repo, close }: { repo: Repo; close: () => void }) {
  const path = "/github/repositories/" + repo.id,
    [page, setPage] = useState(1),
    [artPage, setArtPage] = useState(1),
    [run, setRun] = useState(0),
    [summary, setSummary] = useState<Sync[]>([]),
    act = useAction();
  const runs = useQuery({
    queryKey: ["workflows", repo.id, page],
    queryFn: () =>
      api<{ items: Workflow[]; has_more: boolean }>(
        path + "/runs?page=" + page,
      ),
  });
  const artifacts = useQuery({
    queryKey: ["artifacts", repo.id, run, artPage],
    enabled: !!run,
    queryFn: () =>
      api<{ items: Artifact[]; has_more: boolean }>(
        path + "/runs/" + run + "/artifacts?page=" + artPage,
      ),
  });
  const { github } = useWorkspace();
  const last = github.data?.repositories.find(
    (r) => r.id === repo.id,
  )?.last_sync_at;
  function sync(id?: number) {
    act.mutate(async () => {
      const result = id
        ? [await post<Sync>(path + "/runs/" + id + "/sync")]
        : (await post<{ runs: Sync[] }>(path + "/sync")).runs;
      setSummary(result);
      return "Sync request finished. See artifact outcomes.";
    });
  }
  return (
    <Modal title={repo.owner + "/" + repo.name} close={close}>
      <div className="tools">
        <button disabled={act.isPending} onClick={() => sync()}>
          <RefreshCw size={15} />
          Sync latest runs
        </button>
        <button onClick={() => runs.refetch()}>Refresh workflows</button>
      </div>
      <small>Last sync response · {last ? date(last) : "None recorded"}</small>
      {runs.isPending ? (
        <Loading />
      ) : runs.error ? (
        <ErrorBox error={runs.error} />
      ) : (
        <>
          {runs.data.items.length ? (
            runs.data.items.map((r) => (
              <button
                className="listRow"
                key={r.id}
                onClick={() => {
                  setRun(r.id);
                  setArtPage(1);
                }}
              >
                <span>
                  <b>
                    {r.name || "Workflow"} #{r.id}
                  </b>
                  <small>
                    {r.head_branch} · {r.head_sha?.slice(0, 7)} ·{" "}
                    {date(r.created_at)}
                  </small>
                </span>
                <Pill value={r.conclusion || r.status} />
              </button>
            ))
          ) : (
            <Empty title="No workflow runs" />
          )}
          <Pager page={page} set={setPage} more={runs.data.has_more} />
        </>
      )}
      {!!run && (
        <>
          <h3>Artifacts · run #{run}</h3>
          {artifacts.isPending ? (
            <Loading />
          ) : artifacts.error ? (
            <ErrorBox error={artifacts.error} />
          ) : (
            <>
              {artifacts.data.items.map((a) => (
                <p key={a.id}>
                  {a.name} ·{" "}
                  {a.expired
                    ? "Expired"
                    : a.expires_at
                      ? "Expires " + date(a.expires_at)
                      : "No expiry supplied"}
                </p>
              ))}
              {!artifacts.data.items.length && (
                <Empty title="No uploaded artifacts" />
              )}
              <Pager
                page={artPage}
                set={setArtPage}
                more={artifacts.data.has_more}
              />
              <button
                disabled={act.isPending || !artifacts.data.items.length}
                onClick={() => sync(run)}
              >
                Sync selected run
              </button>
            </>
          )}
        </>
      )}
      {act.error && <ErrorBox error={act.error} />}{" "}
      {summary.map((s) => (
        <article className="evidence" key={s.run_id}>
          <b>Run #{s.run_id}</b>
          <p>
            {Object.entries(s.counts)
              .map(([k, v]) => v + " " + k)
              .join(" · ")}
          </p>
          {s.stopped && <p>{s.stopped}</p>}
          {s.artifacts.map((a, i) => (
            <p key={i}>
              {a.name} · {a.status} {a.message}{" "}
              {a.reports
                ?.filter((r) => r.message)
                .map((r) => r.filename + " " + r.message)
                .join(", ")}
            </p>
          ))}
        </article>
      ))}
    </Modal>
  );
}
export function Repositories() {
  const { github, projects, scope } = useWorkspace(),
    [browse, setBrowse] = useState(false),
    [q, setQ] = useState(""),
    [search, setSearch] = useState(""),
    [page, setPage] = useState(1),
    [pid, setPid] = useState(scope),
    [remove, setRemove] = useState<Repo | null>(null),
    [selected, open] = useState<Repo | null>(null),
    act = useAction();
  const remote = useQuery({
    queryKey: ["remote-repositories", page, search, github.data?.login],
    enabled: browse && !!github.data?.connected,
    queryFn: () =>
      api<{ items: Repo[]; has_more: boolean }>(
        "/github/repositories?page=" +
          page +
          "&q=" +
          encodeURIComponent(search),
      ),
  });
  const links =
    github.data?.repositories.filter((r) => !scope || scope === r.project_id) ||
    [];
  return (
    <>
      <section className="panel">
        <div className="panelHead">
          <h2>Connected repositories</h2>
          {github.data?.connected && (
            <button onClick={() => setBrowse(true)}>Link repository</button>
          )}
        </div>
        {github.isPending ? (
          <Loading />
        ) : github.error ? (
          <ErrorBox error={github.error} />
        ) : links.length ? (
          links.map((r) => (
            <div className="listRow" key={r.id}>
              <GitFork />
              <button className="link" onClick={() => open(r)}>
                {r.owner}/{r.name}
              </button>
              <small>
                {r.default_branch} · {r.visibility}
              </small>
              <button onClick={() => setRemove(r)}>Unlink</button>
            </div>
          ))
        ) : (
          <Empty title="No connected repositories">
            Choose a GitHub repository and link it to a project.
          </Empty>
        )}
      </section>
      {!github.data?.connected && <Integrations />}
      {browse && (
        <Modal title="Link a repository" close={() => setBrowse(false)}>
          <label>
            Destination project
            <select value={pid} onChange={(e) => setPid(+e.target.value)}>
              <option value={0}>Select a project</option>
              {projects.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <form
            className="tools"
            onSubmit={(e) => {
              e.preventDefault();
              setSearch(q);
              setPage(1);
            }}
          >
            <input
              aria-label="Find GitHub repositories"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            <button>Search GitHub</button>
          </form>
          {remote.isPending ? (
            <Loading />
          ) : remote.error ? (
            <ErrorBox error={remote.error} />
          ) : (
            <>
              {remote.data.items.map((r) => (
                <div className="listRow" key={r.id}>
                  <span>
                    {r.owner}/{r.name}
                    <small>
                      {r.visibility} · {r.default_branch}
                    </small>
                  </span>
                  <button
                    disabled={!pid || act.isPending}
                    onClick={() =>
                      act.mutate(async () => {
                        await post("/github/repositories/connect", {
                          repository_id: r.id,
                          project_id: pid,
                        });
                        setBrowse(false);
                        return "Repository linked.";
                      })
                    }
                  >
                    Link
                  </button>
                </div>
              ))}
              {!remote.data.items.length && (
                <Empty title="No matching repositories on this page" />
              )}
              <Pager page={page} set={setPage} more={remote.data.has_more} />
            </>
          )}
          {act.error && <ErrorBox error={act.error} />}
        </Modal>
      )}
      {selected && <Workflows repo={selected} close={() => open(null)} />}
      {remove && (
        <Modal title="Unlink repository?" close={() => setRemove(null)}>
          <p>
            Remove the connection to {remove.owner}/{remove.name}? Previously
            imported runs are retained.
          </p>
          <button
            disabled={act.isPending}
            onClick={() =>
              act.mutate(async () => {
                await api("/github/repositories/" + remove.id, {
                  method: "DELETE",
                });
                setRemove(null);
                return "Repository unlinked.";
              })
            }
          >
            Confirm unlink
          </button>
          {act.error && <ErrorBox error={act.error} />}
        </Modal>
      )}
    </>
  );
}
