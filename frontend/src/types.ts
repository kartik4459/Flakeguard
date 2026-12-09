export type Project = { id: number; name: string };
export type Outcome = "PASSED" | "FAILED" | "ERROR" | "SKIPPED";
export type Result = {
  identity: string | null;
  name: string;
  status: Outcome;
  duration: number | null;
  failure_message: string | null;
  error_message: string | null;
  failure_detail: string | null;
  error_detail: string | null;
};
export type Run = {
  id: number;
  project_id: number;
  report_id: number | null;
  legacy_id: string | null;
  timestamp: string;
  exit_code: number | null;
  results: Result[];
};
export type Analysis = {
  total: number;
  passes: number;
  failures: number;
  skips: number;
  score: number | null;
  classification: string;
  evidence: { run_id: string; status: string }[];
  scored_runs?: number;
  indicators?: Indicators;
};
type Sample = { n: number; failures: number; failure_rate: number };
type Durations = {
  n: number;
  median_seconds: number | null;
  min_seconds: number | null;
  max_seconds: number | null;
};
export type Indicators = {
  failure_rate: number | null;
  wilson95: { lower: number; upper: number } | null;
  timeline: {
    run_id: string;
    database_id: number;
    status: string;
    timestamp: string | null;
    time_basis: "execution" | "receipt";
    duration_seconds: number | null;
  }[];
  sequence: {
    pairs: number;
    transitions: number;
    current_failure_streak: number;
    longest_failure_streak: number;
  } | null;
  comparison:
    | { reason: string }
    | {
        reason: null;
        recent: Sample;
        historical: Sample;
        difference_pp: number;
        trend: string;
        historical_duration: Durations;
        recent_duration: Durations;
        median_change_seconds: number | null;
      };
  duration: Durations;
  environment_comparisons: {
    repository: string;
    revision: string;
    time_basis: string;
    start: string;
    end: string;
    groups: (Sample & { environment: string })[];
  }[];
};
export type Repo = {
  last_sync_at?: string | null;
  id: number;
  name: string;
  owner: string;
  visibility: string | null;
  default_branch: string | null;
  url: string | null;
};
export type Status = {
  connected: boolean;
  authenticated: boolean;
  login: string | null;
  repositories: (Repo & { project_id: number })[];
};
export type Workflow = {
  id: number;
  name: string | null;
  head_branch: string | null;
  head_sha: string | null;
  status: string;
  conclusion: string | null;
  created_at: string;
};
export type Source = { report_id: number; repository: Repo; run: Workflow };
export type Event = {
  action: string;
  reason: string;
  actor: string;
  timestamp: string;
  evidence: {
    summary: Analysis;
    observations: {
      run_id: number;
      results: {
        status: string;
        failure: string | null;
        error: string | null;
      }[];
    }[];
  };
};
export type Entry = {
  id: number;
  project_id: number;
  identity: string;
  active: boolean;
  notice: string;
  events: Event[];
};
export type Bundle = {
  project: Project;
  runs: Run[];
  analysis: Record<string, Analysis>;
  entries: Entry[];
  sources: Source[];
};
export type Artifact = {
  id: number;
  name: string;
  expired: boolean;
  expires_at: string | null;
  size_in_bytes: number;
};
export type Sync = {
  run_id: number;
  counts: Record<string, number>;
  stopped: string | null;
  artifacts: {
    name: string;
    status: string;
    message?: string;
    reports?: { filename: string; status: string; message?: string }[];
  }[];
};
