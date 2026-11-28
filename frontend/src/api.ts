import type {
  AuditEntry,
  Brief,
  Citizen,
  CitizenPage,
  Config,
  DecisionDetail,
  DecisionPage,
  DecisionSummary,
  Execution,
  Health,
  Memo,
  Proposal,
  RunStats,
  RunSummary,
  Sample,
  ScenarioInfo,
  StartedRun,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

type Query = Record<string, string | number | boolean | null | undefined>;

export function withQuery(path: string, query: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== null && value !== undefined && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `${path}?${text}` : path;
}

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: { Accept: "application/json" } };
  if (body !== undefined) {
    init.headers = { Accept: "application/json", "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }
  const response = await fetch(path, init);
  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }
  if (!response.ok) {
    const error = (payload as { error?: { code?: string; message?: string } } | null)?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "http_error",
      error?.message ?? `The server answered ${response.status}.`,
    );
  }
  return payload as T;
}

const part = encodeURIComponent;
const PAGE = 400;

export const api = {
  health: () => call<Health>("GET", "/api/health"),
  scenarios: () => call<ScenarioInfo[]>("GET", "/api/scenarios"),
  config: (scenario: string) => call<Config>("GET", withQuery("/api/config", { scenario })),
  citizens: (offset: number) =>
    call<CitizenPage>("GET", withQuery("/api/citizens", { limit: PAGE, offset })),
  runs: () => call<RunSummary[]>("GET", "/api/runs"),
  run: (runId: string) => call<RunSummary>("GET", `/api/runs/${part(runId)}`),
  startRun: (body: { environment: string; population_size: number; mode: "live"; scenario: string }) =>
    call<StartedRun>("POST", "/api/runs", body),
  stopRun: (runId: string) => call<StartedRun>("POST", `/api/runs/${part(runId)}/stop`),
  stats: (runId: string) => call<RunStats>("GET", `/api/runs/${part(runId)}/stats`),
  decisions: (runId: string, offset: number) =>
    call<DecisionPage>(
      "GET",
      withQuery(`/api/runs/${part(runId)}/decisions`, { limit: PAGE, offset }),
    ),
  decision: (runId: string, citizenId: string) =>
    call<DecisionDetail>("GET", `/api/runs/${part(runId)}/decisions/${part(citizenId)}`),
  samples: () => call<Sample[]>("GET", "/api/samples"),
  importSample: (runId: string) => call<RunSummary>("POST", `/api/samples/${part(runId)}/import`),
  brief: (runId: string) => call<Brief>("POST", `/api/mayor/brief/${part(runId)}`),
  memos: (runId: string) => call<Memo[]>("GET", withQuery("/api/mayor/memos", { run_id: runId })),
  proposals: (filter: { run_id?: string; status?: string }) =>
    call<Proposal[]>("GET", withQuery("/api/mayor/proposals", filter)),
  approve: (
    proposalId: string,
    body: { approver: string; confirm_environment: string | null; experiment_ended: boolean },
  ) => call<Proposal>("POST", `/api/mayor/proposals/${part(proposalId)}/approve`, body),
  reject: (proposalId: string, body: { approver: string; reason: string | null }) =>
    call<Proposal>("POST", `/api/mayor/proposals/${part(proposalId)}/reject`, body),
  execute: (proposalId: string, body: { actor: string; dry_run: boolean }) =>
    call<Execution>("POST", `/api/mayor/proposals/${part(proposalId)}/execute`, body),
  audit: (limit: number) => call<AuditEntry[]>("GET", withQuery("/api/audit", { limit })),
};

export async function allCitizens(): Promise<Citizen[]> {
  const found: Citizen[] = [];
  for (;;) {
    const page = await api.citizens(found.length);
    found.push(...page.citizens);
    if (page.citizens.length === 0 || found.length >= page.total) return found;
  }
}

export async function allDecisions(runId: string): Promise<DecisionSummary[]> {
  const found: DecisionSummary[] = [];
  for (;;) {
    const page = await api.decisions(runId, found.length);
    found.push(...page.decisions);
    if (page.decisions.length === 0 || found.length >= page.total) return found;
  }
}

export function messageOf(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return String(error);
}
