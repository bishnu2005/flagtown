export type Environment = "development" | "production" | "calibration";
export type Decision = "add_to_cart" | "leave";
export type CitizenStatus = "decided" | "excluded" | "error";

export interface Health {
  status: "ok";
  version: string;
  git_sha: string;
  flagsmith: Record<Environment, "configured" | "not_configured">;
  llm: { provider: string; model: string | null; configured: boolean };
}

export interface ScenarioInfo {
  key: string;
  name: string;
  description: string;
  experiment: string;
  flag: string;
  metric_event: string;
  variants: string[];
  items: number;
  sha256: string;
}

export interface VariantInfo {
  value: string;
  flagsmith_key: string;
  role: "control" | "treatment";
  description: string;
}

export interface Config {
  environments: Environment[];
  scenario: string;
  experiment: {
    name: string;
    hypothesis: string;
    flag: string;
    metric_event: string;
    variants: VariantInfo[];
    split: string;
    rollout_percent: number;
  };
  flags: { experiment: string; festival_banner: string; menu_language: string };
  segments: string[];
  prompt: { version: string; sha256: string; render_sha256: string };
  llm: { provider: string; model: string | null; temperature: number };
  population: { default_size: number; seed: number; persona_file: string; sha256: string };
}

export interface Traits {
  age: number;
  age_band: string;
  occupation: string;
  budget_inr: number;
  price_sensitivity: string;
  hunger_level: number;
  time_pressure: string;
  decision_style: string;
  device: string;
  network: string;
  preferred_language: string;
  diet: string;
  tea_preference: string;
  visit_intent: string;
  population: string;
  persona_version: string;
}

export interface Citizen {
  citizen_id: string;
  name: string;
  avatar_seed: number;
  home_tile: [number, number];
  traits: Traits;
  segments: string[];
}

export interface CitizenPage {
  total: number;
  limit: number;
  offset: number;
  segment: string | null;
  citizens: Citizen[];
}

export interface RunSummary {
  run_id: string;
  label: string;
  scenario: string;
  environment: string;
  mode: string;
  status: string;
  population_size: number;
  model: string | null;
  prompt_version: string | null;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  counts: Record<string, number>;
}

export interface StartedRun {
  run_id: string;
  status: string;
}

export interface Sample {
  run_id: string;
  label: string;
  folder: string;
  scenario: string;
  environment: string;
  mode: string;
  status: string;
  population_size: number;
  model: string | null;
  prompt_version: string | null;
  started_at: string | null;
  ended_at: string | null;
  totals: Record<string, number>;
  events: number;
}

export interface VariantStats {
  exposures: number;
  conversions: number;
  conversion_rate: number | null;
  avg_cart_value_inr: number | null;
  errors: number;
  excluded: number;
}

export interface ReasonCount {
  tag: string;
  count: number;
}

export interface StatsTotals {
  citizens: number;
  assigned: number;
  decided: number;
  conversions: number;
  errors: number;
  excluded: number;
  untracked_conversions: number;
}

export interface OfficialVariant {
  exposures: number;
  conversions: number;
  conversion_rate?: number | null;
  credible_interval?: [number, number] | null;
}

export interface OfficialResult {
  source: string;
  experiment_id: number | null;
  variants: Record<string, OfficialVariant>;
  win_probability?: Record<string, number> | null;
  winner?: string | null;
  notes?: string | null;
}

export interface FlagsmithResult {
  id: number;
  run_id: string;
  experiment_id: number | null;
  source: "flagsmith_api" | "entered_from_dashboard";
  recorded_at: string;
  result: OfficialResult;
}

export interface RunStats {
  label: "local mirror";
  segment: string;
  totals: StatsTotals;
  variants: Record<string, VariantStats>;
  segments: Record<string, Record<string, VariantStats>>;
  top_reasons: Record<string, ReasonCount[]>;
  guardrail: { felt_pushy_rate: Record<string, number | null> };
  flagsmith_result?: FlagsmithResult | null;
}

export interface DecisionSummary {
  citizen_id: string;
  identifier: string;
  status: CitizenStatus;
  segments: string[];
  variant: string | null;
  variant_key: string | null;
  language: string | null;
  banner_text: string | null;
  decision: Decision | null;
  items: string[];
  cart_value_inr: number;
  glance_thought: string | null;
  final_thought: string | null;
  reason_tags: string[];
  confidence: number | null;
  latency_ms: number | null;
  tracked: boolean;
  excluded_reason: string | null;
  error_stage: string | null;
  created_at: string | null;
}

export interface DecisionPage {
  run_id: string;
  total: number;
  limit: number;
  offset: number;
  decisions: DecisionSummary[];
}

export interface MenuItem {
  id: string;
  name: string;
  price_inr: number;
}

export interface DecisionDetail extends DecisionSummary {
  run_id: string;
  error_message: string | null;
  snapshot_text: string | null;
  snapshot_sha256: string | null;
  snapshot_text_english: string | null;
  menu: { sections?: { items?: MenuItem[] }[] } | null;
  menu_english: { sections?: { items?: MenuItem[] }[] } | null;
  model: string | null;
  temperature: number | null;
  prompt_version: string | null;
  prompt_sha256: string | null;
}

export interface Memo {
  memo_id: string;
  run_id: string;
  markdown: string;
  created_at: string;
  source: "llm" | "template_fallback" | "template";
  model: string | null;
}

export type ProposalStatus = "pending" | "approved" | "rejected" | "executed" | "failed";

export interface Proposal {
  id: string;
  run_id: string | null;
  memo_id: string | null;
  kind: "set_winner_value" | "create_followup_flag" | "toggle_flag";
  title: string;
  rationale: string;
  environment: string;
  risk: string;
  reversible: boolean;
  commands: string[];
  status: ProposalStatus;
  created_at: string;
  decided_by: string | null;
  decided_at: string | null;
  executed_at: string | null;
  result: Record<string, unknown> | null;
  confirm_with: string;
  needs_experiment_ended: boolean;
}

export interface Brief {
  memo: Memo;
  proposals: Proposal[];
}

export interface Attempt {
  command: string;
  via: "flagsmith-cli" | "admin-api" | "dry-run";
  outcome: "ok" | "error" | "dry_run";
  detail: string | null;
}

export interface Execution {
  proposal: Proposal;
  dry_run: boolean;
  attempts: Attempt[];
}

export interface AuditEntry {
  id: number;
  at: string;
  actor: string;
  action: string;
  proposal_id: string | null;
  environment: string | null;
  command: string | null;
  outcome: string;
  detail: string | null;
  dry_run: boolean;
}

export interface RunEvent {
  seq: number;
  type: string;
  run_id: string;
  ts: string;
  citizen_id: string | null;
  data: Record<string, unknown>;
}
