import { createContext, useContext, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, bundle, pages } from "./api";
import type { Project, Status } from "./types";
function useWorkspaceState() {
  const cache = useQueryClient();
  const [scope, setScope] = useState(0),
    [min, setMinState] = useState(() => {
      const saved = Number(localStorage.getItem("fg-min"));
      return Number.isSafeInteger(saved) && saved >= 2 ? saved : 10;
    });
  const [light, setLight] = useState(
    () => localStorage.getItem("fg-theme") === "light",
  );
  const [notice, notify] = useState(""),
    [dialog, setDialog] = useState<"project" | "import" | "search" | null>(
      null,
    );
  const projects = useQuery({
    queryKey: ["projects"],
    queryFn: () => pages<Project>("/projects"),
  });
  const github = useQuery({
    queryKey: ["github"],
    queryFn: () => api<Status>("/github/status"),
  });
  const bundles = useQuery({
    queryKey: ["workspace", projects.data?.map((p) => p.id), min],
    enabled: !!projects.data,
    queryFn: () =>
      Promise.all((projects.data || []).map((p) => bundle(p, min))),
  });
  const all = bundles.data || [];
  return {
    scope,
    setScope,
    min,
    setMin: (n: number) => {
      if (Number.isSafeInteger(n) && n >= 2) {
        setMinState(n);
        localStorage.setItem("fg-min", String(n));
      }
    },
    light,
    toggle: () => {
      localStorage.setItem("fg-theme", light ? "dark" : "light");
      setLight(!light);
    },
    projects,
    github,
    bundles,
    all,
    visible: all.filter((b) => !scope || b.project.id === scope),
    notice,
    notify,
    dialog,
    setDialog,
    refresh: () => cache.invalidateQueries(),
  };
}
const Context = createContext<ReturnType<typeof useWorkspaceState> | null>(
  null,
);
export function Workspace({ children }: { children: ReactNode }) {
  const value = useWorkspaceState();
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
export function useWorkspace() {
  const v = useContext(Context);
  if (!v) throw Error("Missing workspace");
  return v;
}
