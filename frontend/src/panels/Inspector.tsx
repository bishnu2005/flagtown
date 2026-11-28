import { useEffect, useState } from "react";
import { ApiError, api, messageOf } from "../api";
import { humanize, rupees } from "../format";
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
  return detail.items.map((id) => names.get(id) ?? humanize(id)).join(", ");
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
        setProblem(error instanceof ApiError && error.status === 404 ? "Still at the stall: no decision saved yet." : messageOf(error));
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
            {traits.age}, {humanize(traits.occupation)} · budget {rupees(traits.budget_inr)} ({traits.price_sensitivity} price
            sensitivity)
          </dd>
          <dt>Today</dt>
          <dd>
            hunger {traits.hunger_level}/5 · {traits.time_pressure} time pressure · {humanize(traits.visit_intent)} ·{" "}
            {traits.decision_style}
          </dd>
          <dt>Phone</dt>
          <dd>
            {humanize(traits.device)} on {traits.network}
          </dd>
          <dt>Tastes</dt>
          <dd>
            reads {traits.preferred_language} · {humanize(traits.diet)} · {humanize(traits.tea_preference)}
          </dd>
          {person && person.segments.length > 0 && (
            <>
              <dt>Segments</dt>
              <dd>{person.segments.map(humanize).join(", ")}</dd>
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
                · saw <i className="swatch" style={{ background: variantColor(detail.variant, order) }} /> {detail.variant}
              </span>
            )}
          </h3>
          {detail.status === "decided" ? (
            <>
              <p>
                <b>{detail.decision === "add_to_cart" ? `Added ${itemNames(detail)} · ${rupees(detail.cart_value_inr)}` : "Left without buying"}</b>
              </p>
              {detail.glance_thought && <p className="thought">First glance: “{detail.glance_thought}”</p>}
              {detail.final_thought && <p className="thought">Why: “{detail.final_thought}”</p>}
              <div className="chips">
                {detail.reason_tags.map((tag) => (
                  <span className="chip" key={tag}>
                    {humanize(tag)}
                  </span>
                ))}
              </div>
            </>
          ) : (
            <p>
              {detail.status === "excluded"
                ? `Not enrolled by Flagsmith (${detail.excluded_reason ?? "no reason given"}).`
                : `No decision: ${detail.error_stage ?? "error"}. ${detail.error_message ?? ""}`}
            </p>
          )}
          {detail.snapshot_text && (
            <>
              <h3>What they read</h3>
              <pre className="snapshot">{detail.snapshot_text}</pre>
            </>
          )}
          <p className="muted">
            {detail.model ?? "—"} · prompt {detail.prompt_version ?? "—"}
            {detail.latency_ms !== null ? ` · ${(detail.latency_ms / 1000).toFixed(1)} s` : ""}
          </p>
        </>
      )}
    </section>
  );
}
