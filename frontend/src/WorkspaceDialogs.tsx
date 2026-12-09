import {useState} from "react";
import {Link,useNavigate} from "react-router-dom";
import {FileUp,ChevronRight} from "lucide-react";
import {nav} from "./navigation";
import {api,post} from "./api";
import type {Project} from "./types";
import {useWorkspace} from "./workspace";
import {Filter} from "./pages/Records";
import {ErrorBox,Modal,Empty,useAction} from "./components";
export function Forms() {
  const { dialog, setDialog, scope, setScope, projects, all } = useWorkspace(),
    navigate = useNavigate(),
    [name, setName] = useState(""),
    [pid, setPid] = useState(scope || projects.data?.[0]?.id || 0),
    [files, setFiles] = useState<File[]>([]),
    [feedback, setFeedback] = useState<string[]>([]),
    [q, setQ] = useState(""),
    act = useAction();
  const close = () => setDialog(null);
  const fileIssue = files.length > 32 ? "Choose up to 32 files per batch." :
    files.some(f => f.size > 10 * 1024 * 1024) ? "Each report must be at most 10 MiB." :
    files.reduce((total, f) => total + f.size, 0) >= 32 * 1024 * 1024 ? "Split this batch to fit the 32 MiB request limit." : "";
  if (dialog === "search") {
    const options = [
      ...nav.map(([path, label]) => ({ path, label })),
      ...all.map((b) => ({
        path: "/projects/" + b.project.id,
        label: b.project.name,
      })),
      ...all.flatMap((b) =>
        Object.keys(b.analysis).map((id) => ({
          path:
            "/projects/" +
            b.project.id +
            "/cases?test=" +
            encodeURIComponent(id),
          label: b.project.name + " / " + id,
        })),
      ),
    ];
    return (
      <Modal title="Search workspace" close={close}>
        <Filter value={q} set={setQ} label="Search pages, projects, or tests" />
        {options
          .filter((x) => x.label.toLowerCase().includes(q.toLowerCase()))
          .slice(0, 20)
          .map((x, i) => (
            <Link className="listRow" key={i} to={x.path} onClick={close}>
              {x.label}
              <ChevronRight size={14} />
            </Link>
          ))}
        {!options.some((x) =>
          x.label.toLowerCase().includes(q.toLowerCase()),
        ) && <Empty title="No matches" />}
      </Modal>
    );
  }
  if (dialog === "project")
    return (
      <Modal title="Create project" close={close}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            act.mutate(async () => {
              const p = await post<Project>("/projects", { name: name.trim() });
              setScope(p.id);
              navigate("/projects/" + p.id);
              close();
              return "Project created.";
            });
          }}
        >
          <label>
            Project name
            <input
              required
              maxLength={200}
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          {act.error && <ErrorBox error={act.error} />}
          <button className="primary" disabled={!name.trim() || act.isPending}>
            Create project
          </button>
        </form>
      </Modal>
    );
  return (
    <Modal title="Import JUnit reports" close={close}>
      {!projects.data?.length ? (
        <>
          <p>Create a project to store these reports.</p>
          <button onClick={() => setDialog("project")}>Create project</button>
        </>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            act.mutate(async () => {
              const body = new FormData();
              files.forEach((f) => body.append("files", f));
              const rows = await api<
                { filename: string; status: string; message?: string }[]
              >("/projects/" + pid + "/reports/import", {
                method: "POST",
                body,
              });
              setFeedback(
                rows.map(
                  (r) =>
                    r.filename +
                    " · " +
                    r.status +
                    (r.message ? " · " + r.message : ""),
                ),
              );
              return (
                rows.filter((r) => r.status === "imported").length +
                " imported · " +
                rows.filter((r) => r.status === "duplicate").length +
                " duplicate · " +
                rows.filter((r) => r.status === "invalid").length +
                " invalid."
              );
            });
          }}
        >
          <label>
            Destination project
            <select value={pid} onChange={(e) => setPid(+e.target.value)}>
              {projects.data.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="uploadArea">
            <FileUp />
            JUnit XML files
            <input
              type="file"
              accept=".xml,application/xml"
              multiple
              onChange={(e) => {
                setFiles(Array.from(e.target.files || []));
                setFeedback([]);
              }}
            />
          </label>
          {fileIssue && <p role="alert">{fileIssue}</p>}
          {act.error && <ErrorBox error={act.error} />}
          <button
            className="primary"
            disabled={!pid || !files.length || !!fileIssue || act.isPending}
          >
            Import reports
          </button>
          {feedback.map((f, i) => (
            <small key={i}>{f}</small>
          ))}
        </form>
      )}
    </Modal>
  );
}
