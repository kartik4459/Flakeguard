import type { Analysis, Bundle, Entry, Project, Run, Source } from "./types";
const base = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const url = new URL(base + path, window.location.origin);
  if (!["127.0.0.1", "localhost", "[::1]"].includes(url.hostname) ||
      !["http:", "https:"].includes(url.protocol) || url.username || url.password) {
    throw Error("Configure a loopback API address.");
  }
  const response = await fetch(url.href, { ...init, cache: "no-store", redirect: "error" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((e) => e.msg).join("; ")
          : "Request failed (" +
            response.status +
            "). Check that the local API is running.",
    );
  }
  return response.status === 204 ? undefined : response.json();
}
export function post<T>(path: string, body?: unknown) {
  return api<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}
export async function pages<T>(path: string, numbered = false) {
  const rows: T[] = [];
  for (let page = 1; ; page++) {
    const params = numbered
      ? "per_page=100&page=" + page
      : "limit=100&offset=" + (page - 1) * 100;
    const batch = await api<T[]>(path + "?" + params);
    rows.push(...batch);
    if (batch.length < 100) return rows;
  }
}
export async function bundle(project: Project, min: number): Promise<Bundle> {
  const path = "/projects/" + project.id;
  const [runs, analysis, entries, sources] = await Promise.all([
    pages<Run>(path + "/runs"),
    api<Record<string, Analysis>>(path + "/analysis?min_runs=" + min),
    api<Entry[]>(path + "/quarantine?include_restored=true"),
    pages<Source>("/github" + path + "/sources", true),
  ]);
  return { project, runs, analysis, entries, sources };
}
