import { useEffect, useState } from "react";
import { ApiError, api, messageOf } from "../api";
import { nice, rupees, words } from "../format";
import { variantColor } from "../town/palette";
import type { Citizen, DecisionDetail } from "../types";

interface InspectorProps {
  runId: string;
  citizenId: string;
  person: Citizen | undefined;
  settled: boolean;
  order: readonly string[];
  onClose: () => void;
}

function itemNames(detail: DecisionDetail): string {
  const names = new Map<string, string>();
  for (const section of detail.menu?.sections ?? []) {
    for (const item of section.items ?? []) names.set(item.id, item.name);
  }
  return detail.items.map((id) => names.get(id) ?? words(id)).join(", ");
}

export function Inspector({ runId, citizenId, person, settled, order, onClose }: InspectorProps) {
  const [detail, setDetail] = useState<DecisionDetail | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setDetail(null);
    setProblem(null);
    api
      .decision(runId, citizenId)
      .then((found) => {
        if (!cancelled) setDetail(found);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setProblem(error instanceof ApiError && error.status === 404 ? "Still at the stall, deciding." : messageOf(error));
      });
    return () => {
      cancelled = true;
    };
  }, [runId, citizenId, settled]);

  const traits = person?.traits;
  return (
    <section className="card inspector">
      <div className="card-head">
        <h2>{person?.name ?? citizenId}</h2>
        <button type="button" className="quiet" onClick={onClose} aria-label="Close the citizen panel">
          Close
        </button>
      </div>
      {traits && (
        <dl className="facts">
          <dt>Who</dt>
          <dd>
            {traits.age}, {words(traits.occupation)} · budget {rupees(traits.budget_inr)} ({traits.price_sensitivity} price
            sensitivity)
          </dd>
          <dt>Today</dt>
          <dd>
            hunger {traits.hunger_level}/5 · {traits.time_pressure} time pressure · {words(traits.visit_intent)} ·{" "}
            {traits.decision_style}
          </dd>
          <dt>Phone</dt>
          <dd>
            {words(traits.device)} on {traits.network}
          </dd>
          <dt>Tastes</dt>
          <dd>
            reads {({ en: "English", hi: "Hindi" } as Record<string, string>)[traits.preferred_language] ?? traits.preferred_language} · {words(traits.diet)} · {words(traits.tea_preference)}
          </dd>
          {person && person.segments.length > 0 && (
            <>
              <dt>Groups</dt>
              <dd>{person.segments.map(words).join(", ")}</dd>
            </>
          )}
        </dl>
      )}
      {problem && <p className="muted">{problem}</p>}
      {detail && (
        <>
          <h3>
            What they did{" "}
            {detail.variant && (
              <span className="muted">
                · saw <i className="swatch" style={{ background: variantColor(detail.variant, order) }} /> {nice(detail.variant)}
              </span>
            )}
          </h3>
          {detail.status === "decided" ? (
            <>
              <p>
                <b>{detail.decision === "add_to_cart" ? `Bought ${itemNames(detail)} for ${rupees(detail.cart_value_inr)}` : "Left without buying"}</b>
              </p>
              {detail.glance_thought && <p className="thought">First glance: “{detail.glance_thought}”</p>}
              {detail.final_thought && <p className="thought">Why: “{detail.final_thought}”</p>}
              <div className="chips">
                {detail.reason_tags.map((tag) => (
                  <span className="chip" key={tag}>
                    {words(tag)}
                  </span>
                ))}
              </div>
            </>
          ) : (
            <p>
              {detail.status === "excluded"
                ? `Flagsmith didn't let this citizen into the test (${detail.excluded_reason ?? "no reason given"}).`
                : `Couldn't decide, so it isn't counted (${words(detail.error_stage ?? "error")}). ${detail.error_message ?? ""}`}
            </p>
          )}
          {detail.snapshot_text && (
            <>
              <h3>Exactly what they read</h3>
              <pre className="snapshot">{detail.snapshot_text}</pre>
            </>
          )}
          <p className="muted small">
            Decided by {detail.model ?? "—"}
            {detail.latency_ms !== null ? ` in ${(detail.latency_ms / 1000).toFixed(1)} s` : ""}
          </p>
        </>
      )}
    </section>
  );
}
