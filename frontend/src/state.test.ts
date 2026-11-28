import { describe, expect, it } from "vitest";
import { recordedEvents } from "./recordings";
import { FEED_LIMIT, emptyView, reduce, type RunView } from "./state";
import type { DecisionSummary, FlagsmithResult, RunEvent, RunStats } from "./types";

const events = recordedEvents();
const ofType = (type: string) => events.filter((e) => e.type === type);
const assigned = new Map(ofType("citizen.assigned").map((e) => [e.citizen_id, e.data.variant]));
const names = new Map(ofType("citizen.spawned").map((e) => [e.citizen_id, e.data.name]));

function play(list: RunEvent[], start: RunView): RunView {
  return list.reduce((view, event) => reduce(view, { type: "event", event }), start);
}

const replayStart = reduce(emptyView, { type: "stream", mode: "replay" });

describe("replaying the committed live run", () => {
  const view = play(events, replayStart);
  const outcomes = events.filter(
    (e) =>
      e.type === "citizen.decided" ||
      e.type === "citizen.excluded" ||
      (e.type === "citizen.error" && e.data.stage !== "track"),
  );

  it("lists every visit's outcome once, newest first", () => {
    expect(view.feed).toHaveLength(Math.min(outcomes.length, FEED_LIMIT));
    expect(view.feed[0].citizenId).toBe(outcomes[outcomes.length - 1].citizen_id);
    expect(new Set(view.feed.map((e) => e.citizenId)).size).toBe(view.feed.length);
  });

  it("tags each decision with the variant Flagsmith assigned that citizen", () => {
    for (const entry of view.feed.filter((e) => e.status === "decided")) {
      expect(entry.variant).toBe(assigned.get(entry.citizenId));
    }
  });

  it("keeps each decision exactly as recorded", () => {
    const decided = new Map(ofType("citizen.decided").map((e) => [e.citizen_id, e.data]));
    for (const entry of view.feed.filter((e) => e.status === "decided")) {
      const data = decided.get(entry.citizenId);
      expect(data).toBeDefined();
      expect(entry.decision).toBe(data?.decision);
      expect(entry.thought).toBe(data?.final_thought);
      expect(entry.tags).toEqual(data?.reason_tags);
      expect(entry.cartValue).toBe(data?.cart_value_inr);
    }
  });

  it("ends with the run's last stats and its final status", () => {
    const stats = ofType("stats.updated");
    expect(view.stats).toEqual(stats[stats.length - 1].data);
    expect(view.status).toBe(ofType("run.completed")[0].data.status);
    expect(view.events).toBe(events.length);
  });

  it("names every citizen from their spawn event", () => {
    for (const [id, name] of names) expect(view.names[id as string]).toBe(name);
  });
});

describe("joining a run that is already going", () => {
  it("starts from the snapshot's recent decisions, then adds new ones on top", () => {
    const decided = ofType("citizen.decided");
    const half = Math.floor(decided.length / 2);
    const recent = decided.slice(0, half).map((e) => ({
      citizen_id: e.citizen_id,
      name: names.get(e.citizen_id),
      variant: assigned.get(e.citizen_id),
      ...e.data,
    }));
    const snapshot: RunEvent = {
      seq: 0,
      type: "snapshot",
      run_id: events[0].run_id,
      ts: decided[half].ts,
      citizen_id: null,
      data: { run: { run_id: events[0].run_id, status: "running" }, stats: null, decisions: recent },
    };
    let view = play([snapshot], reduce(emptyView, { type: "stream", mode: "live" }));
    expect(view.status).toBe("running");
    expect(view.feed.map((e) => e.citizenId)).toEqual(recent.map((r) => r.citizen_id).reverse());
    expect(view.feed.every((e) => e.variant === assigned.get(e.citizenId))).toBe(true);
    const next = decided[half];
    const nextAssigned = ofType("citizen.assigned").find((e) => e.citizen_id === next.citizen_id);
    if (!nextAssigned) throw new Error("the recording assigns every decided citizen");
    view = play([nextAssigned, next], view);
    expect(view.feed[0].citizenId).toBe(next.citizen_id);
    expect(view.feed[0].variant).toBe(assigned.get(next.citizen_id));
    expect(view.feed).toHaveLength(half + 1);
  });
});

describe("failures are never turned into decisions", () => {
  const base = ofType("citizen.assigned")[0];

  it("shows an error and an exclusion as their own entries, with no decision", () => {
    const view = play(
      [
        { ...base, type: "citizen.error", data: { stage: "decide", message: "timeout" } },
        { ...base, citizen_id: "c9999", type: "citizen.excluded", data: { reason: "no variant" } },
      ],
      reduce(emptyView, { type: "stream", mode: "live" }),
    );
    expect(view.feed.map((e) => [e.status, e.decision, e.note])).toEqual([
      ["excluded", null, "no variant"],
      ["error", null, "decide"],
    ]);
  });

  it("flags a decision whose conversion event could not be sent", () => {
    const decided = ofType("citizen.decided").find((e) => e.data.decision === "add_to_cart");
    if (!decided) throw new Error("the recording has a conversion");
    const view = play(
      [decided, { ...decided, type: "citizen.error", data: { stage: "track", message: "flagsmith down" } }],
      reduce(emptyView, { type: "stream", mode: "live" }),
    );
    expect(view.feed).toHaveLength(1);
    expect(view.feed[0].status).toBe("decided");
    expect(view.feed[0].note).toBe("conversion not sent");
  });
});

describe("loading a finished run from the API", () => {
  const stats = ofType("stats.updated").at(-1)?.data as unknown as RunStats;
  const left = new Map(ofType("citizen.left").map((e) => [e.citizen_id, e.ts]));
  const summaries: DecisionSummary[] = ofType("citizen.decided").map((e) => ({
    citizen_id: e.citizen_id as string,
    identifier: `id-${e.citizen_id}`,
    status: "decided",
    segments: [],
    variant: (assigned.get(e.citizen_id) as string) ?? null,
    variant_key: null,
    language: null,
    banner_text: null,
    decision: e.data.decision as "add_to_cart" | "leave",
    items: e.data.items as string[],
    cart_value_inr: e.data.cart_value_inr as number,
    glance_thought: null,
    final_thought: e.data.final_thought as string,
    reason_tags: e.data.reason_tags as string[],
    confidence: null,
    latency_ms: null,
    tracked: e.data.decision === "add_to_cart",
    excluded_reason: null,
    error_stage: null,
    created_at: left.get(e.citizen_id) ?? null,
  }));
  const official = { id: 1, run_id: events[0].run_id, experiment_id: 1, source: "flagsmith_api", recorded_at: events[0].ts, result: { source: "flagsmith_api", experiment_id: 1, variants: {} } } as FlagsmithResult;

  it("orders decisions newest first and takes the official result from the stats", () => {
    const view = reduce(reduce(emptyView, { type: "select", runId: events[0].run_id, status: "completed" }), {
      type: "loaded",
      stats: { ...stats, flagsmith_result: official },
      decisions: [...summaries].reverse(),
    });
    const newestFirst = [...summaries].sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""));
    expect(view.feed.map((e) => e.citizenId)).toEqual(newestFirst.map((s) => s.citizen_id));
    expect(view.official).toBe(official);
  });

  it("starts a replay from an empty feed but keeps the official result", () => {
    const loaded = reduce(emptyView, { type: "loaded", stats: { ...stats, flagsmith_result: official }, decisions: summaries });
    const replaying = reduce(loaded, { type: "stream", mode: "replay" });
    expect(replaying.feed).toEqual([]);
    expect(replaying.stats).toBeNull();
    expect(replaying.official).toBe(official);
    expect(replaying.streaming).toBe("replay");
  });
});

describe("the festival banner", () => {
  it("follows what citizens were shown and what the world poller reports", () => {
    const base = ofType("citizen.assigned")[0];
    let view = play([{ ...base, data: { ...base.data, banner_text: "Festival" } }], replayStart);
    expect(view.banner).toBe("Festival");
    view = play([{ ...base, type: "world.flags_changed", data: { festival_banner: { enabled: false, text: "Festival" } } }], view);
    expect(view.banner).toBeNull();
  });
});
