import { clockTime, plural, span } from "../format";
import { variantColor } from "../town/palette";
import type { Config, RunSummary } from "../types";

interface ExperimentCardProps {
  config: Config;
  run: RunSummary;
}

export function ExperimentCard({ config, run }: ExperimentCardProps) {
  const { experiment } = config;
  const order = experiment.variants.map((v) => v.value);
  return (
    <section className="card">
      <h2>{experiment.name}</h2>
      <p className="hypothesis">{experiment.hypothesis}</p>
      <ul className="variants">
        {experiment.variants.map((variant) => (
          <li key={variant.value}>
            <i className="swatch" style={{ background: variantColor(variant.value, order) }} />
            <div>
              <b>{variant.value}</b> <span className="muted">({variant.role})</span>
              <div className="muted">{variant.description}</div>
            </div>
          </li>
        ))}
      </ul>
      <dl className="facts">
        <dt>Flag</dt>
        <dd>
          <code>{experiment.flag}</code> · split {experiment.split} · {experiment.rollout_percent}% rollout
        </dd>
        <dt>Metric</dt>
        <dd>
          <code>{experiment.metric_event}</code>
        </dd>
        <dt>Run</dt>
        <dd>
          <code>{run.run_id}</code> · {run.environment} · {run.mode} · {run.status} ·{" "}
          {plural(run.population_size, "citizen")}
        </dd>
        <dt>When</dt>
        <dd>
          {clockTime(run.started_at)} · {span(run.started_at, run.ended_at)}
        </dd>
        <dt>Citizens</dt>
        <dd>
          {run.model ? <code>{run.model}</code> : "—"} · prompt <code>{run.prompt_version ?? "—"}</code>
        </dd>
      </dl>
    </section>
  );
}
