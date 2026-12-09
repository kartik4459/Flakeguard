import {useState,useEffect} from "react";
import {Link,NavLink,Route,Routes,useNavigate,useLocation} from "react-router-dom";
import {useQuery} from "@tanstack/react-query";
import {AnimatePresence, MotionConfig, motion} from "framer-motion";
import {AudioWaveform,Boxes,Check,ChevronDown,ChevronRight,FileUp,Github,Menu,Moon,PanelLeftClose,PanelLeftOpen,RefreshCw,Search,Settings2,Sun,X} from "lucide-react";
import {api} from "./api";
import {Empty,BoundaryState} from "./components";
import {Workspace,useWorkspace} from "./workspace";
import {Charts,Overview} from "./pages/Overview";
import {Tests,Runs,Quarantine} from "./pages/Records";
import {Repositories,Integrations} from "./pages/GitHub";
import {ProjectList,ProjectPage} from "./pages/Projects";
import {Preferences} from "./pages/Settings";
import {Forms} from "./WorkspaceDialogs";
import {nav,descriptions} from "./navigation";
function Shell() {
  const ws = useWorkspace(),
    location = useLocation(),
    navigate = useNavigate(),
    [collapsed, collapse] = useState(false),
    [mobile, showMobile] = useState(false),
    [refreshing, setRefreshing] = useState(false);
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api<{ status: string }>("/health"),
  });
  const { setDialog, notice, notify, setScope } = ws;
  const current = nav.find(([path]) =>
    path === "/"
      ? location.pathname === "/"
      : location.pathname.split("/")[1] === path.slice(1),
  );
  const id = location.pathname.match(/^\/projects\/(\d+)/)?.[1],
    project = id ? ws.all.find((b) => b.project.id === +id)?.project : null;
  const title = project?.name || current?.[1] || "Page not found",
    data = ws.visible;
  useEffect(() => {
    document.documentElement.dataset.theme = ws.light ? "light" : "dark";
  }, [ws.light]);
  useEffect(() => {
    if (project) setScope(project.id);
  }, [project, setScope]);
  useEffect(() => {
    document.title = title + " · FlakeGuard";
    showMobile(false);
  }, [title, location.pathname]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setDialog("search");
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [setDialog]);
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => notify(""), 4200);
      return () => clearTimeout(t);
    }
  }, [notice, notify]);
  return (
    <div
      className={
        "shell " +
        (collapsed ? "collapsed " : "") +
        (mobile ? "mobileOpen" : "")
      }
    >
      {mobile && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => showMobile(false)}
        />
      )}
      <motion.aside layout="position">
        <Link className="brand" to="/">
          <b className="brandMark">
            <AudioWaveform size={24} strokeWidth={2.6} />
          </b>
          <span>FlakeGuard</span>
        </Link>
        <div className="sideGroup">Workspace</div>
        <nav>
          {nav.map(([path, label, Icon], i) => (
            <div key={path}>
              {i === 7 && <div className="sideGroup">Preferences</div>}
              <NavLink
                end={path === "/"}
                to={path}
                title={label}
                className={({ isActive }) =>
                  "navLink " + (isActive ? "active" : "")
                }
              >
                <Icon size={17} />
                <span>{label}</span>
              </NavLink>
            </div>
          ))}
        </nav>
        <footer>
          <div className="backend">
            <i className={health.data && !health.error ? "online" : ""} />
            <span>
              {health.data && !health.error
                ? "Backend online"
                : health.isPending
                  ? "Checking backend"
                  : "Backend unavailable"}
            </span>
          </div>
          <button
            onClick={() => collapse(!collapsed)}
            aria-label="Toggle sidebar"
          >
            {collapsed ? (
              <PanelLeftOpen size={17} />
            ) : (
              <PanelLeftClose size={17} />
            )}
            <span>Collapse sidebar</span>
          </button>
        </footer>
      </motion.aside>
      <div className="mainShell">
        <div className="topbar">
          <button
            className="mobileBtn"
            aria-label="Open navigation"
            onClick={() => showMobile(true)}
          >
            <Menu />
          </button>
          <div className="projectSelect">
            <Boxes size={16} />
            <select
              aria-label="Project scope"
              value={id ? +id : ws.scope}
              onChange={(e) => {
                ws.setScope(+e.target.value);
                if (id)
                  navigate(
                    +e.target.value ? "/projects/" + e.target.value : "/",
                  );
              }}
            >
              <option value={0}>All projects</option>
              {ws.projects.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <ChevronDown size={13} />
          </div>
          <div className="topActions">
            <button
              className="searchBtn"
              onClick={() => ws.setDialog("search")}
              aria-label="Search workspace"
            >
              <Search size={15} />
              <span>Search workspace</span>
              <kbd>Ctrl K</kbd>
            </button>
            <Link to="/integrations" className="githubState">
              <Github size={16} />
              <span>
                {ws.github.isPending
                  ? "Checking GitHub"
                  : ws.github.error
                    ? "GitHub unavailable"
                    : ws.github.data?.authenticated
                      ? "Authenticated"
                      : ws.github.data?.connected
                        ? "Public access"
                        : "Disconnected"}
              </span>
            </Link>
            <button
              className="iconBtn"
              aria-label="Toggle theme"
              onClick={ws.toggle}
            >
              {ws.light ? <Moon size={17} /> : <Sun size={17} />}
            </button>
            <Link
              className="iconBtn"
              to="/settings"
              aria-label="Workspace settings"
            >
              <Settings2 size={17} />
            </Link>
          </div>
        </div>
        <main>
          <div className="crumb">
            <Boxes size={13} />
            Workspace <ChevronRight size={12} />
            {current?.[1] || title}
            {project && (
              <>
                {" "}
                <ChevronRight size={12} />
                {project.name}
              </>
            )}
          </div>
          <div className="pageHead">
            <div>
              <h1>{title === "Overview" ? "Workspace overview" : title}</h1>
              <p>
                {project
                  ? "Project test history and reliability."
                  : descriptions[title]}
              </p>
            </div>
            {(title === "Overview" || project || title === "Test Runs") && (
              <div className="tools">
                <button
                  className="iconBtn"
                  aria-label="Refresh workspace"
                  disabled={refreshing}
                  onClick={async () => {
                    setRefreshing(true);
                    try {
                      await ws.refresh();
                    } finally {
                      setRefreshing(false);
                    }
                  }}
                >
                  <RefreshCw size={16} />
                </button>
                <button
                  className="primary"
                  onClick={() => ws.setDialog("import")}
                >
                  <FileUp size={16} />
                  Import report
                </button>
              </div>
            )}
          </div>
          <motion.div
            key={location.pathname + location.search}
            initial={{ opacity: 0.6, y: 5 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.16 }}
          >
            <Routes>
              <Route
                path="/"
                element={
                  <BoundaryState>
                    <Overview data={data} />
                  </BoundaryState>
                }
              />
              <Route
                path="/projects"
                element={
                  <BoundaryState>
                    <ProjectList />
                  </BoundaryState>
                }
              />
              <Route
                path="/projects/:id/:tab?"
                element={
                  <BoundaryState>
                    <ProjectPage />
                  </BoundaryState>
                }
              />
              <Route path="/repositories" element={<Repositories />} />
              <Route
                path="/runs"
                element={
                  <BoundaryState>
                    <Runs data={data} />
                  </BoundaryState>
                }
              />
              <Route
                path="/flaky"
                element={
                  <BoundaryState>
                    <Tests data={data} />
                  </BoundaryState>
                }
              />
              <Route
                path="/quarantine"
                element={
                  <BoundaryState>
                    <Quarantine data={data} />
                  </BoundaryState>
                }
              />
              <Route
                path="/analytics"
                element={
                  <BoundaryState>
                    <Charts data={data} extended />
                  </BoundaryState>
                }
              />
              <Route path="/integrations" element={<Integrations />} />
              <Route path="/settings" element={<Preferences />} />
              <Route
                path="*"
                element={
                  <Empty title="Page not found">
                    <Link to="/">Return to overview</Link>
                  </Empty>
                }
              />
            </Routes>
          </motion.div>
        </main>
      </div>
      {ws.dialog && <Forms key={ws.dialog} />}
      <AnimatePresence>
        {ws.notice && (
          <motion.div
            role="status"
            className="toast"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
          >
            <Check size={16} />
            {ws.notice}
            <button
              aria-label="Dismiss notification"
              onClick={() => ws.notify("")}
            >
              <X size={14} />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <Workspace>
        <Shell />
      </Workspace>
    </MotionConfig>
  );
}
