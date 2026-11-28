import type { CitizenStatus, Decision, DecisionSummary, FlagsmithResult, RunEvent, RunStats } from "./types";

export const FEED_LIMIT = 200;

export interface FeedEntry {
  citizenId: string;
  status: CitizenStatus;
  variant: string | null;
  decision: Decision | null;
  items: string[];
  cartValue: number;
  thought: string | null;
  tags: string[];
  note: string | null;
}

export interface RunView {
  runId: string | null;
  status: string | null;
  stats: RunStats | null;
  official: FlagsmithResult | null;
  feed: FeedEntry[];
  names: Record<string, string>;
  variants: Record<string, string>;
  banner: string | null;
  failure: string | null;
  streaming: "live" | "replay" | null;
  events: number;
}

export const emptyView: RunView = {
  runId: null,
  status: null,
  stats: null,
  official: null,
  feed: [],
  names: {},
  variants: {},
  banner: null,
  failure: null,
  streaming: null,
  events: 0,
};

export type Action =
  | { type: "select"; runId: string; status: string }
  | { type: "loaded"; stats: RunStats; decisions: DecisionSummary[] }
  | { type: "stream"; mode: "live" | "replay" }
  | { type: "event"; event: RunEvent }
  | { type: "stats"; stats: RunStats }
  | { type: "status"; status: string }
  | { type: "dismiss" }
  | { type: "ended" };

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function decisionOf(value: unknown): Decision | null {
  return value === "add_to_cart" || value === "leave" ? value : null;
}

function entryFromSummary(summary: DecisionSummary): FeedEntry {
  let note: string | null = null;
  if (summary.status === "excluded") note = summary.excluded_reason ?? "not enrolled";
  if (summary.status === "error") note = summary.error_stage ?? "error";
  if (summary.status === "decided" && summary.decision === "add_to_cart" && !summary.tracked) {
    note = "conversion not sent";
  }
  return {
    citizenId: summary.citizen_id,
    status: summary.status,
    variant: summary.variant,
    decision: summary.status === "decided" ? summary.decision : null,
    items: summary.items,
    cartValue: summary.cart_value_inr,
    thought: summary.final_thought,
    tags: summary.reason_tags,
    note,
  };
}

function entryFromRecent(raw: Record<string, unknown>): FeedEntry {
  return {
    citizenId: String(raw.citizen_id),
    status: "decided",
    variant: text(raw.variant),
    decision: decisionOf(raw.decision),
    items: strings(raw.items),
    cartValue: typeof raw.cart_value_inr === "number" ? raw.cart_value_inr : 0,
    thought: text(raw.final_thought),
    tags: strings(raw.reason_tags),
    note: null,
  };
}

function push(feed: FeedEntry[], entry: FeedEntry): FeedEntry[] {
  return [entry, ...feed].slice(0, FEED_LIMIT);
}

function applyEvent(view: RunView, event: RunEvent): RunView {
  const data = event.data;
  const id = event.citizen_id;
  switch (event.type) {
    case "snapshot": {
      const run = (data.run ?? {}) as Record<string, unknown>;
      const recent = Array.isArray(data.decisions) ? (data.decisions as Record<string, unknown>[]) : [];
      const names = { ...view.names };
      for (const raw of recent) {
        if (typeof raw.name === "string") names[String(raw.citizen_id)] = raw.name;
      }
      return {
        ...view,
        status: text(run.status) ?? view.status,
        stats: (data.stats as RunStats | null) ?? view.stats,
        feed: recent.map(entryFromRecent).reverse().slice(0, FEED_LIMIT),
        names,
      };
    }
    case "run.started":
      return { ...view, status: "running" };
    case "citizen.spawned":
      if (!id) return view;
      return { ...view, names: { ...view.names, [id]: text(data.name) ?? id } };
    case "citizen.assigned":
      if (!id) return view;
      return {
        ...view,
        variants: { ...view.variants, [id]: text(data.variant) ?? "" },
        banner: text(data.banner_text),
      };
    case "citizen.decided":
      if (!id) return view;
      return {
        ...view,
        feed: push(view.feed, {
          citizenId: id,
          status: "decided",
          variant: view.variants[id] || null,
          decision: decisionOf(data.decision),
          items: strings(data.items),
          cartValue: typeof data.cart_value_inr === "number" ? data.cart_value_inr : 0,
          thought: text(data.final_thought),
          tags: strings(data.reason_tags),
          note: null,
        }),
      };
    case "citizen.error": {
      if (!id) return view;
      const stage = text(data.stage) ?? "error";
      if (stage === "track") {
        return {
          ...view,
          feed: view.feed.map((entry) =>
            entry.citizenId === id && entry.status === "decided"
              ? { ...entry, note: "conversion not sent" }
              : entry,
          ),
        };
      }
      return {
        ...view,
        feed: push(view.feed, {
          citizenId: id,
          status: "error",
          variant: view.variants[id] || null,
          decision: null,
          items: [],
          cartValue: 0,
          thought: null,
          tags: [],
          note: stage,
        }),
      };
    }
    case "citizen.excluded":
      if (!id) return view;
      return {
        ...view,
        feed: push(view.feed, {
          citizenId: id,
          status: "excluded",
          variant: null,
          decision: null,
          items: [],
          cartValue: 0,
          thought: null,
          tags: [],
          note: text(data.reason) ?? "not enrolled",
        }),
      };
    case "stats.updated":
      return { ...view, stats: data as unknown as RunStats };
    case "world.flags_changed": {
      const banner = (data.festival_banner ?? {}) as { enabled?: boolean; text?: string | null };
      return { ...view, banner: banner.enabled ? (banner.text ?? null) : null };
    }
    case "run.completed":
      return { ...view, status: text(data.status) ?? "completed" };
    case "run.failed":
      return { ...view, status: "failed", failure: text(data.message) ?? "The run failed." };
    case "error":
      return { ...view, failure: text(data.message) ?? "The server refused the stream." };
    default:
      return view;
  }
}

export function reduce(view: RunView, action: Action): RunView {
  switch (action.type) {
    case "select":
      return { ...emptyView, runId: action.runId, status: action.status };
    case "loaded":
      return {
        ...view,
        stats: action.stats,
        official: action.stats.flagsmith_result ?? null,
        feed: [...action.decisions]
          .sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""))
          .map(entryFromSummary)
          .slice(0, FEED_LIMIT),
        variants: Object.fromEntries(
          action.decisions.filter((d) => d.variant).map((d) => [d.citizen_id, d.variant as string]),
        ),
        banner: null,
        failure: null,
      };
    case "stream":
      return {
        ...view,
        streaming: action.mode,
        stats: action.mode === "replay" ? null : view.stats,
        feed: action.mode === "replay" ? [] : view.feed,
        variants: action.mode === "replay" ? {} : view.variants,
        banner: null,
        failure: null,
        events: 0,
      };
    case "event":
      return { ...applyEvent(view, action.event), events: view.events + 1 };
    case "stats":
      return {
        ...view,
        stats: action.stats,
        official: action.stats.flagsmith_result ?? view.official,
      };
    case "status":
      return { ...view, status: action.status };
    case "dismiss":
      return { ...view, failure: null };
    case "ended":
      return { ...view, streaming: null };
  }
}
