import type {LucideIcon} from "lucide-react";
import {LayoutDashboard,FolderOpen,GitFork,FlaskConical,Waypoints,ShieldCheck,ChartNoAxesCombined,Plug,SlidersHorizontal} from "lucide-react";
export const nav: [string, string, LucideIcon][] = [
  ["/", "Overview", LayoutDashboard],
  ["/projects", "Projects", FolderOpen],
  ["/repositories", "Repositories", GitFork],
  ["/runs", "Test Runs", FlaskConical],
  ["/flaky", "Flaky Tests", Waypoints],
  ["/quarantine", "Quarantine", ShieldCheck],
  ["/analytics", "Analytics", ChartNoAxesCombined],
  ["/integrations", "Integrations", Plug],
  ["/settings", "Settings", SlidersHorizontal],
];
export const descriptions: Record<string, string> = {
  Overview: "Test reliability and execution health across your workspace.",
  Projects: "Manage your projects and their test evidence.",
  Repositories: "Browse linked repositories, workflows, and report artifacts.",
  "Test Runs": "Inspect imported executions and their original outcomes.",
  "Flaky Tests": "Investigate tests with inconsistent results.",
  Quarantine: "Review active decisions, evidence, and recovery signals.",
  Analytics: "Explore execution patterns and reliability over time.",
  Integrations: "Manage access to external test evidence.",
  Settings: "Configure your local workspace preferences.",
};
