import { nice, percent, plural, rupees, runRef, SMALL_SAMPLE, words } from "../format";
import { variantColor } from "../town/palette";
import type { FlagsmithResult, RunStats, RunSummary, VariantInfo } from "../types";

interface ResultsCardProps {
  run: RunSummary;
  stats: RunStats | null;
  official: FlagsmithResult | null;
  variants: VariantInfo[];
  segments: string[];
  segment: string;
  onSegment: (segment: string) => void;
}

interface ScoreProps {
  name: string;
  order: string[];
  role?: string;
  visitors: number;
  bought: number;
  rate: number | null;
  lines: string[];
}

function Score({ name, order, role, visitors, bought, rate, lines }: ScoreProps) {
  const enough = visitors >= SMALL_SAMPLE;
  return (
    <div className="score" style={{ borderTopColor: variantColor(name, order) }}>
      <div className="score-name">
        {nice(name)}
        {role && <span className="muted"> · {role}</span>}
      </div>
      <div className="score-big">{enough ? percent(rate) : "Too few"}</div>
      <div className="score-sub">
        {bought} of {plural(visitors, "visitor")} bought
      </div>
      {lines.map((line) => (
        <div className="score-sub muted" key={line}>
          {line}
        </div>
      ))}
    </div>
  );
}

function Official({ official, order }: { official: FlagsmithResult; order: string[] }) {
  const result = official.result;
  const names = [...order.filter((v) => v in result.variants), ...Object.keys(result.variants).filter((v) => !order.includes(v))];
  return (
    <>
      <div className="scores">
        {names.map((name) => {
          const block = result.variants[name];
          const rate = block.conversion_rate ?? (block.exposures ? block.conversions / block.exposures : null);
          const interval = block.credible_interval;
          const win = result.win_probability?.[name];
          const lines = [
            ...(interval ? [`Likely between ${percent(interval[0])} and ${percent(interval[1])}`] : []),
            ...(win !== undefined ? [`${percent(win)} chance it is the better one`] : []),
          ];
          return (
            <Score
              key={name}
              name={name}
              order={order}
              visitors={block.exposures}
              bought={block.conversions}
              rate={rate}
              lines={lines}
            />
          );
        })}
      </div>
      <p className="muted small">
        {official.source === "flagsmith_api" ? "Read from Flagsmith's experiment results." : "Typed in from the Flagsmith dashboard."}
        {result.winner ? ` Flagsmith's winner: ${nice(result.winner)}.` : ""}
      </p>
    </>
  );
}

export function ResultsCard({ run, stats, official, variants, segments, segment, onSegment }: ResultsCardProps) {
  const order = variants.map((v) => v.value);
  const roles = Object.fromEntries(variants.map((v) => [v.value, v.role === "control" ? "current version" : "new version"]));
  const blocks = stats ? (segment === "all" ? stats.variants : (stats.segments[segment] ?? {})) : {};
  const ref = runRef(run.label, run.run_id);
  return (
    <section className="card">
      <div className="card-head">
        <h2>Results</h2>
        <label className="field inline">
          <span>Who</span>
          <select value={segment} onChange={(event) => onSegment(event.target.value)}>
            <option value="all">Everyone</option>
            {segments.map((s) => (
              <option key={s} value={s}>
                {nice(s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!stats ? (
        <p className="muted">No decisions yet.</p>
      ) : (
        <>
          <div className="scores">
            {order.map((name) => {
              const block = blocks[name];
              const lines = [
                ...(block?.avg_cart_value_inr != null ? [`Average spend ${rupees(block.avg_cart_value_inr)}`] : []),
                ...(block && block.errors > 0 ? [`${plural(block.errors, "citizen")} couldn't decide, not counted`] : []),
              ];
              return (
                <Score
                  key={name}
                  name={name}
                  order={order}
                  role={roles[name]}
                  visitors={block?.exposures ?? 0}
                  bought={block?.conversions ?? 0}
                  rate={block?.conversion_rate ?? null}
                  lines={lines}
                />
              );
            })}
          </div>
          <p className="muted small">
            Counted by FlagTown from this run. With fewer than {SMALL_SAMPLE} visitors a percentage would mean nothing, so it
            says "Too few".
          </p>
          <h3>Why people decided</h3>
          <div className="reasons">
            {order.map((name) => (
              <div key={name}>
                <div className="reason-head">
                  <i className="swatch" style={{ background: variantColor(name, order) }} /> {nice(name)}
                </div>
                <div className="chips">
                  {(stats.top_reasons[name] ?? []).map((r) => (
                    <span className="chip" key={r.tag}>
                      {words(r.tag)} <b>{r.count}</b>
                    </span>
                  ))}
                  {(stats.top_reasons[name] ?? []).length === 0 && <span className="muted">none yet</span>}
                </div>
              </div>
            ))}
          </div>
          <h3>Did anyone feel pushed?</h3>
          <p>
            {order.map((name, i) => (
              <span key={name}>
                {i > 0 && " · "}
                {nice(name)}: {percent(stats.guardrail.felt_pushy_rate[name])}
              </span>
            ))}
          </p>
        </>
      )}
      <h3>Official result from Flagsmith</h3>
      {official ? (
        <Official official={official} order={order} />
      ) : run.label.startsWith("Recording") ? (
        <p className="muted">Recordings come without one: they're for watching again.</p>
      ) : (
        <p className="muted">
          Not in yet. Flagsmith works it out from the visits; read it with <code>uv run flagtown results fetch {ref}</code>.
        </p>
      )}
    </section>
  );
}
