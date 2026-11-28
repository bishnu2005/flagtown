import { clean, clockTime, modelName, nice, plural, span } from "../format";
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
      <h2>What's being tested</h2>
      <p className="lead">{clean(experiment.name)}</p>
      <p className="hypothesis">{clean(experiment.hypothesis)}</p>
      <ul className="variants">
        {experiment.variants.map((variant) => (
          <li key={variant.value}>
            <i className="swatch" style={{ background: variantColor(variant.value, order) }} />
            <div>
              <b>{nice(variant.value)}</b>{" "}
              <span className="muted">{variant.role === "control" ? "the current version" : "the new version"}</span>
              <div className="muted">{clean(variant.description)}</div>
            </div>
          </li>
        ))}
      </ul>
      <dl className="facts">
        <dt>Success means</dt>
        <dd>{nice(experiment.metric_event)}</dd>
        <dt>Split</dt>
        <dd>
          {experiment.split} for {experiment.rollout_percent === 100 ? "everyone" : `${experiment.rollout_percent}% of visitors`}
        </dd>
        <dt>In Flagsmith</dt>
        <dd>a flag with these two versions, and an experiment that counts each visit and purchase</dd>
        <dt>This run</dt>
        <dd>
          {run.label} · {nice(run.environment)} · {plural(run.population_size, "citizen")} · {clockTime(run.started_at)} ·{" "}
          took {span(run.started_at, run.ended_at)}
        </dd>
        <dt>Citizens' AI</dt>
        <dd>{modelName(run.model)}</dd>
      </dl>
    </section>
  );
}
