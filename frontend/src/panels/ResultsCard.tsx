import { conversionCell, humanize, percent, plural, rupees } from "../format";
import { variantColor } from "../town/palette";
import type { FlagsmithResult, RunStats, VariantInfo } from "../types";

interface ResultsCardProps {
  runId: string;
  stats: RunStats | null;
  official: FlagsmithResult | null;
  variants: VariantInfo[];
  segments: string[];
  segment: string;
  onSegment: (segment: string) => void;
}

function Official({ official, order }: { official: FlagsmithResult; order: string[] }) {
  const result = official.result;
  const names = [...order.filter((v) => v in result.variants), ...Object.keys(result.variants).filter((v) => !order.includes(v))];
  return (
    <>
      <table className="numbers">
        <thead>
          <tr>
            <th>Variant</th>
            <th>Exposures</th>
            <th>Conversions</th>
            <th>Rate</th>
            <th>Credible interval</th>
            <th>Win probability</th>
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
                  <i className="swatch" style={{ background: variantColor(name, order) }} /> {name}
                </td>
                <td>{block.exposures}</td>
                <td>{block.conversions}</td>
                <td>{percent(rate)}</td>
                <td>{interval ? `${percent(interval[0])}–${percent(interval[1])}` : "—"}</td>
                <td>{win === undefined ? "—" : percent(win)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="muted">
        {official.source === "flagsmith_api" ? "Fetched from Flagsmith's experiment results API" : "Entered from the Flagsmith dashboard"}
        {result.winner ? ` · winner: ${result.winner}` : ""}
      </p>
    </>
  );
}

export function ResultsCard({ runId, stats, official, variants, segments, segment, onSegment }: ResultsCardProps) {
  const order = variants.map((v) => v.value);
  const roles = Object.fromEntries(variants.map((v) => [v.value, v.role]));
  const blocks = stats ? (segment === "all" ? stats.variants : (stats.segments[segment] ?? {})) : {};
  const anyErrors = order.some((v) => (blocks[v]?.errors ?? 0) > 0);
  return (
    <section className="card">
      <div className="card-head">
        <h2>Results</h2>
        <label className="field inline">
          <span>Segment</span>
          <select value={segment} onChange={(event) => onSegment(event.target.value)}>
            <option value="all">everyone</option>
            {segments.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <h3>Local mirror</h3>
      {!stats ? (
        <p className="muted">No decisions yet.</p>
      ) : (
        <>
          <table className="numbers">
            <thead>
              <tr>
                <th>Variant</th>
                <th>Visitors</th>
                <th>Added</th>
                <th>Conversion</th>
                <th>Avg cart</th>
                {anyErrors && <th>Errors</th>}
              </tr>
            </thead>
            <tbody>
              {order.map((name) => {
                const block = blocks[name];
                return (
                  <tr key={name}>
                    <td>
                      <i className="swatch" style={{ background: variantColor(name, order) }} /> {name}
                      {roles[name] === "control" && <span className="muted"> · control</span>}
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
          <p className="muted">
            {plural(stats.totals.citizens, "citizen")} · {stats.totals.excluded} not enrolled ·{" "}
            {plural(stats.totals.errors, "error")} (errors never become decisions)
          </p>
          <h3>Why</h3>
          <div className="reasons">
            {order.map((name) => (
              <div key={name}>
                <div className="reason-head">
                  <i className="swatch" style={{ background: variantColor(name, order) }} /> {name}
                </div>
                <div className="chips">
                  {(stats.top_reasons[name] ?? []).map((r) => (
                    <span className="chip" key={r.tag}>
                      {humanize(r.tag)} <b>{r.count}</b>
                    </span>
                  ))}
                  {(stats.top_reasons[name] ?? []).length === 0 && <span className="muted">none yet</span>}
                </div>
              </div>
            ))}
          </div>
          <h3>Guardrail</h3>
          <p>
            Felt pushy:{" "}
            {order.map((name, i) => (
              <span key={name}>
                {i > 0 && " · "}
                {name} {percent(stats.guardrail.felt_pushy_rate[name])}
              </span>
            ))}
          </p>
        </>
      )}
      <h3>Flagsmith (official)</h3>
      {official ? (
        <Official official={official} order={order} />
      ) : (
        <p className="muted">
          Not recorded for this run yet. Fetch it with <code>uv run flagtown results fetch {runId}</code>.
        </p>
      )}
    </section>
  );
}
