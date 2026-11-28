import { clean, inHindi, nice, rupees, words } from "../format";
import { PixelIcon } from "../PixelIcon";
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

function outcome(entry: FeedEntry): { text: string; kind: "added" | "left" | "error" | "excluded" } {
  if (entry.status === "excluded") return { text: "not let in by Flagsmith", kind: "excluded" };
  if (entry.status === "error") return { text: "couldn't decide (not counted)", kind: "error" };
  if (entry.decision === "add_to_cart") return { text: `bought ${rupees(entry.cartValue)}`, kind: "added" };
  return { text: "left", kind: "left" };
}

export function Feed({ entries, nameOf, order, selected, onPick, limit = 60 }: FeedProps) {
  return (
    <section className="card feed">
      <h2>What citizens decided</h2>
      {entries.length === 0 ? (
        <p className="muted">Decisions appear here as citizens visit. Click one to see what they read.</p>
      ) : (
        <ol>
          {entries.slice(0, limit).map((entry) => {
            const result = outcome(entry);
            return (
              <li key={entry.citizenId}>
                <button
                  type="button"
                  className={`feed-row${entry.citizenId === selected ? " selected" : ""}`}
                  onClick={() => onPick(entry.citizenId)}
                >
                  <PixelIcon kind={result.kind} />
                  <span className="feed-main">
                    <span className="feed-top">
                      <b>{nameOf(entry.citizenId)}</b>
                      <span className={`outcome ${result.kind}`}>{result.text}</span>
                      {entry.variant && (
                        <span className="muted">
                          <i className="swatch" style={{ background: variantColor(entry.variant, order) }} /> saw{" "}
                          {nice(entry.variant)}
                        </span>
                      )}
                    </span>
                    {entry.thought &&
                      (inHindi(entry.thought) ? (
                        <span className="muted small">Wrote this thought in Hindi.</span>
                      ) : (
                        <span className="thought">“{clean(entry.thought)}”</span>
                      ))}
                    {(entry.tags.length > 0 || (entry.note && entry.status === "decided")) && (
                      <span className="chips">
                        {entry.tags.map((tag) => (
                          <span className="chip" key={tag}>
                            {words(tag)}
                          </span>
                        ))}
                        {entry.note && entry.status === "decided" && <span className="chip bad">{entry.note}</span>}
                      </span>
                    )}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
