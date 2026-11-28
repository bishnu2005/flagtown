import { humanize, rupees } from "../format";
import type { FeedEntry } from "../state";
import { variantColor } from "../town/palette";

interface FeedProps {
  entries: FeedEntry[];
  nameOf: (citizenId: string) => string;
  order: readonly string[];
  selected: string | null;
  onPick: (citizenId: string) => void;
  limit?: number;
}

function outcome(entry: FeedEntry): string {
  if (entry.status === "excluded") return "not enrolled";
  if (entry.status === "error") return `couldn't decide (${humanize(entry.note ?? "error")})`;
  if (entry.decision === "add_to_cart") return `added ${rupees(entry.cartValue)}`;
  return "left";
}

export function Feed({ entries, nameOf, order, selected, onPick, limit = 60 }: FeedProps) {
  return (
    <section className="card feed">
      <h2>What citizens decided</h2>
      {entries.length === 0 ? (
        <p className="muted">Decisions appear here as citizens visit.</p>
      ) : (
        <ol>
          {entries.slice(0, limit).map((entry) => (
            <li key={entry.citizenId}>
              <button
                type="button"
                className={`feed-row${entry.citizenId === selected ? " selected" : ""}`}
                onClick={() => onPick(entry.citizenId)}
              >
                <i className="swatch" style={{ background: variantColor(entry.variant, order) }} />
                <span className="feed-main">
                  <span className="feed-top">
                    <b>{nameOf(entry.citizenId)}</b>
                    <span className={`outcome ${entry.decision === "add_to_cart" ? "good" : entry.status === "decided" ? "" : "bad"}`}>
                      {outcome(entry)}
                    </span>
                    {entry.variant && <span className="muted">{entry.variant}</span>}
                  </span>
                  {entry.thought && <span className="thought">“{entry.thought}”</span>}
                  {(entry.tags.length > 0 || (entry.note && entry.status === "decided")) && (
                    <span className="chips">
                      {entry.tags.map((tag) => (
                        <span className="chip" key={tag}>
                          {humanize(tag)}
                        </span>
                      ))}
                      {entry.note && entry.status === "decided" && <span className="chip bad">{entry.note}</span>}
                    </span>
                  )}
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
