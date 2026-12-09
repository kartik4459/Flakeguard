import {useState} from "react";
import {Link,NavLink,useParams} from "react-router-dom";
import {Plus,FolderGit2,ChevronRight} from "lucide-react";
import {Filter,Tests,Runs,Quarantine} from "./Records";
import {Overview,Charts} from "./Overview";
import {Empty,Paging} from "../components";
import {useWorkspace} from "../workspace";
export function ProjectList() {
  const { visible, github, setDialog, setScope } = useWorkspace(),
    [q, set] = useState("");
  const rows = visible.filter((b) =>
    b.project.name.toLowerCase().includes(q.toLowerCase()),
  );
  return (
    <section className="panel">
      <div className="panelHead">
        <Filter value={q} set={set} label="Search projects" />
        <button onClick={() => setDialog("project")}>
          <Plus size={15} />
          New project
        </button>
      </div>
      {rows.length ? (
        <Paging
          items={rows}
          render={(items) =>
            items.map((b) => (
              <Link
                className="listRow"
                key={b.project.id}
                to={"/projects/" + b.project.id}
                onClick={() => setScope(b.project.id)}
              >
                <FolderGit2 />
                <span>
                  <b>{b.project.name}</b>
                  <small>
                    {b.runs.length} runs · {Object.keys(b.analysis).length}{" "}
                    monitored ·{" "}
                    {github.data?.repositories.filter(
                      (r) => r.project_id === b.project.id,
                    ).length ?? "—"}{" "}
                    repositories
                  </small>
                </span>
                <ChevronRight size={16} />
              </Link>
            ))
          }
        />
      ) : (
        <Empty title="No matching projects">
          Create a project to collect its test reports.
        </Empty>
      )}
    </section>
  );
}
export function ProjectPage() {
  const { id, tab = "overview" } = useParams(),
    { all } = useWorkspace(),
    b = all.find((b) => b.project.id === Number(id));
  if (!b)
    return (
      <Empty title="Project not found">
        <Link to="/projects">Browse projects</Link>
      </Empty>
    );
  const tabs = [
    ["overview", "Overview"],
    ["runs", "Test Runs"],
    ["cases", "Test Cases"],
    ["flaky", "Flaky Tests"],
    ["quarantine", "Quarantine"],
    ["analytics", "Analytics"],
  ];
  return (
    <>
      <nav className="tabs">
        {tabs.map(([slug, label]) => (
          <NavLink
            key={slug}
            className={tab === slug ? "chosen" : ""}
            to={"/projects/" + id + "/" + slug}
          >
            {label}
          </NavLink>
        ))}
      </nav>
      {tab === "overview" ? (
        <Overview data={[b]} />
      ) : tab === "runs" ? (
        <Runs data={[b]} />
      ) : tab === "quarantine" ? (
        <Quarantine data={[b]} />
      ) : tab === "analytics" ? (
        <Charts data={[b]} extended />
      ) : tab === "cases" || tab === "flaky" ? (
        <Tests key={tab} data={[b]} allCases={tab === "cases"} />
      ) : (
        <Empty title="Unknown project view" />
      )}
    </>
  );
}
