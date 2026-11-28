import { conversionCell, nice, percent, plural, rupees, runRef, SMALL_SAMPLE, words } from "../format";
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

function Menu({ name, order }: { name: string; order: string[] }) {
  return (
    <>
      <i className="swatch" style={{ background: variantColor(name, order) }} /> {nice(name)}
    </>
  );
}

function Official({ official, order }: { official: FlagsmithResult; order: string[] }) {
  const result = official.result;
  const names = [...order.filter((v) => v in result.variants), ...Object.keys(result.variants).filter((v) => !order.includes(v))];
  return (
    <>
      <table className="numbers">
        <thead>
          <tr>
            <th>Version</th>
            <th>Visitors</th>
            <th>Bought</th>
            <th>Conversion</th>
            <th>Likely range</th>
            <th>Chance it's best</th>
          </tr>
        </thead>
        <tbody>
          {names.map((name) => {
            const block = result.variants[name];
            const rate = block.conversion_rate ?? (block.exposures ? block.conversions / block.exposures : null);
            const interval = block.credible_interval;
            const win = result.win_probability?.[name];
            return (
              <tr key={name}>
                <td>
                  <Menu name={name} order={order} />
                </td>
                <td>{block.exposures}</td>
                <td>{block.conversions}</td>
                <td>{percent(rate)}</td>
                <td>{interval ? `${percent(interval[0])} to ${percent(interval[1])}` : "—"}</td>
                <td>{win === undefined ? "—" : percent(win)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="muted">
        {official.source === "flagsmith_api" ? "Read from Flagsmith's experiment results." : "Typed in from the Flagsmith dashboard."}
        {result.winner ? ` Winner: ${nice(result.winner)}.` : ""}
      </p>
    </>
  );
}

export function ResultsCard({ run, stats, official, variants, segments, segment, onSegment }: ResultsCardProps) {
  const order = variants.map((v) => v.value);
  const blocks = stats ? (segment === "all" ? stats.variants : (stats.segments[segment] ?? {})) : {};
  const anyErrors = order.some((v) => (blocks[v]?.errors ?? 0) > 0);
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
          <table className="numbers">
            <thead>
              <tr>
                <th>Version</th>
                <th>Visitors</th>
                <th>Bought</th>
                <th>Conversion</th>
                <th>Avg spend</th>
                {anyErrors && <th>Errors</th>}
              </tr>
            </thead>
            <tbody>
              {order.map((name) => {
                const block = blocks[name];
                return (
                  <tr key={name}>
                    <td>
                      <Menu name={name} order={order} />
                    </td>
                    <td>{block?.exposures ?? 0}</td>
                    <td>{block?.conversions ?? 0}</td>
                    <td>{block ? conversionCell(block) : "—"}</td>
                    <td>{rupees(block?.avg_cart_value_inr)}</td>
                    {anyErrors && <td>{block?.errors ?? 0}</td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="muted small">
            Counted here from this run. Under {SMALL_SAMPLE} visitors a rate isn't shown: too few to mean anything.{" "}
            {stats.totals.errors > 0 ? `${plural(stats.totals.errors, "citizen")} couldn't decide and aren't counted as decisions.` : ""}
          </p>
          <h3>Why people decided</h3>
          <div className="reasons">
            {order.map((name) => (
              <div key={name}>
                <div className="reason-head">
                  <Menu name={name} order={order} />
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
