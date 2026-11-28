import { useCallback, useEffect, useState } from "react";
import { api, messageOf } from "../api";
import { clockTime, place, statusWords, words } from "../format";
import { parseInline, type Inline } from "../markdown";
import { MarkdownView } from "../MarkdownView";
import type { AuditEntry, Execution, Memo, Proposal, RunSummary } from "../types";

const APPROVER_KEY = "flagtown.approver";

function storedName(): string {
  try {
    return window.localStorage.getItem(APPROVER_KEY) ?? "";
  } catch {
    return "";
  }
}

function storeName(name: string): void {
  try {
    window.localStorage.setItem(APPROVER_KEY, name);
  } catch {
    return;
  }
}

function InlineText({ text }: { text: string }) {
  const render = (nodes: Inline[]) =>
    nodes.map((node, i) =>
      node.kind === "code" ? (
        <code key={i}>{node.text}</code>
      ) : node.kind === "text" ? (
        <span key={i}>{node.text}</span>
      ) : node.kind === "strong" ? (
        <strong key={i}>{render(node.children)}</strong>
      ) : (
        <em key={i}>{render(node.children)}</em>
      ),
    );
  return <>{render(parseInline(text))}</>;
}

const ACTION_WORDS: Record<string, string> = {
  brief: "Wrote a report",
  approve: "Approved",
  reject: "Turned down",
  execute: "Ran it",
  replace: "Replaced an older copy",
};

interface SuggestionProps {
  proposal: Proposal;
  approver: string;
  fromAnotherRun: boolean;
  onDone: () => Promise<void>;
  onProblem: (message: string) => void;
}

function Suggestion({ proposal, approver, fromAnotherRun, onDone, onProblem }: SuggestionProps) {
  const [typed, setTyped] = useState("");
  const [ended, setEnded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [execution, setExecution] = useState<Execution | null>(null);
  const who = approver.trim();

  const act = async (work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
      await onDone();
    } catch (error) {
      onProblem(messageOf(error));
    } finally {
      setBusy(false);
    }
  };

  const approve = () =>
    act(async () => {
      await api.approve(proposal.id, { approver: who, confirm_environment: typed.trim() || null, experiment_ended: ended });
    });
  const reject = () =>
    act(async () => {
      await api.reject(proposal.id, { approver: who, reason: null });
    });
  const execute = (dryRun: boolean) =>
    act(async () => {
      setExecution(await api.execute(proposal.id, { actor: who, dry_run: dryRun }));
    });

  const confirmed = typed.trim() === proposal.confirm_with && (!proposal.needs_experiment_ended || ended);
  const live = proposal.confirm_with === "production";
  return (
    <article className={`suggestion status-${proposal.status}`}>
      <header>
        <h3>{proposal.title}</h3>
        <span className={`badge ${proposal.status}`}>{statusWords(proposal.status, proposal.decided_by)}</span>
      </header>
      {fromAnotherRun && <p className="muted small">Suggested earlier, after another run. Still waiting for you.</p>}
      <p>
        <InlineText text={proposal.rationale} />
      </p>
      <dl className="facts compact">
        <dt>Where it changes</dt>
        <dd>{place(proposal.environment)}</dd>
        <dt>Risk</dt>
        <dd>
          {proposal.risk}, {proposal.reversible ? "can be undone" : "can't be undone"}
        </dd>
        {proposal.decided_by && !proposal.decided_by.startsWith("mayor:") && (
          <>
            <dt>Decided</dt>
            <dd>
              by {proposal.decided_by}, {clockTime(proposal.decided_at)}
            </dd>
          </>
        )}
      </dl>
      <details>
        <summary>The exact Flagsmith command</summary>
        <pre className="commands">{proposal.commands.join("\n")}</pre>
      </details>
      {proposal.status === "pending" && (
        <div className="actions">
          <label className="field">
            <span>
              To approve, type <b>{proposal.confirm_with}</b>
              {live ? " (this reaches your live environment)" : ""}
            </span>
            <input value={typed} onChange={(event) => setTyped(event.target.value)} autoComplete="off" spellCheck={false} />
          </label>
          {proposal.needs_experiment_ended && (
            <label className="check">
              <input type="checkbox" checked={ended} onChange={(event) => setEnded(event.target.checked)} />
              I've ended the experiment in the Flagsmith dashboard
            </label>
          )}
          <button type="button" className="primary" disabled={busy || !who || !confirmed} onClick={() => void approve()}>
            Approve
          </button>
          <button type="button" disabled={busy || !who} onClick={() => void reject()}>
            Turn down
          </button>
          {!who && <span className="muted small">Put your name in first.</span>}
        </div>
      )}
      {proposal.status === "approved" && (
        <div className="actions">
          <button type="button" disabled={busy || !who} onClick={() => void execute(true)}>
            Preview (changes nothing)
          </button>
          <button type="button" className="primary" disabled={busy || !who} onClick={() => void execute(false)}>
            Run it in Flagsmith
          </button>
        </div>
      )}
      {execution && (
        <div className="execution">
          <h4>{execution.dry_run ? "Preview: this is what would run" : "What ran"}</h4>
          <ul>
            {execution.attempts.map((attempt, i) => (
              <li key={i}>
                <code>{attempt.command}</code>{" "}
                <b>{attempt.outcome === "ok" ? "worked" : attempt.outcome === "dry_run" ? "not run" : "failed"}</b>
                {attempt.detail && attempt.outcome === "error" ? `: ${attempt.detail}` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}
    </article>
  );
}

interface MayorPanelProps {
  run: RunSummary;
}

export function MayorPanel({ run }: MayorPanelProps) {
  const [memo, setMemo] = useState<Memo | null>(null);
  const [waiting, setWaiting] = useState<Proposal[]>([]);
  const [settled, setSettled] = useState<Proposal[]>([]);
  const [history, setHistory] = useState<AuditEntry[]>([]);
  const [approver, setApprover] = useState(storedName);
  const [writing, setWriting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [mine, pending, approved, memos, audit] = await Promise.all([
      api.proposals({ run_id: run.run_id }),
      api.proposals({ status: "pending" }),
      api.proposals({ status: "approved" }),
      api.memos(run.run_id),
      api.audit(200),
    ]);
    const open = [...pending, ...approved];
    setMemo(memos[0] ?? null);
    setWaiting(open);
    setSettled(mine.filter((p) => p.status !== "pending" && p.status !== "approved"));
    const ids = new Set([...open, ...mine].map((p) => p.id));
    setHistory(audit.filter((row) => row.proposal_id !== null && ids.has(row.proposal_id)));
  }, [run.run_id]);

  useEffect(() => {
    setMemo(null);
    setWaiting([]);
    setSettled([]);
    setHistory([]);
    setProblem(null);
    load().catch((error: unknown) => setProblem(messageOf(error)));
  }, [load]);

  const write = async () => {
    setWriting(true);
    setProblem(null);
    try {
      await api.brief(run.run_id);
      await load();
    } catch (error) {
      setProblem(messageOf(error));
    } finally {
      setWriting(false);
    }
  };

  const finished = run.status !== "running";
  return (
    <main className="mayor">
      <section className="card guide">
        <h2>The Mayor</h2>
        <p>
          The Mayor is an AI assistant that reviews a finished run for you. It never changes anything in Flagsmith on its
          own.
        </p>
        <ol className="steps">
          <li>
            <b>It writes a report.</b> It reads this run's results and the reasons citizens gave, and says which version did
            better and why. The numbers come straight from the data; the AI only writes the sentences, and a check
            rejects any number it made up.
          </li>
          <li>
            <b>It suggests next steps.</b> Each suggestion is one change to your Flagsmith project, for example switching a
            flag on or creating a new flag for the next test. It doesn't suggest the same change twice.
          </li>
          <li>
            <b>You decide.</b> Approve or turn down each one. To approve, you type where the change happens:{" "}
            <b>development</b> is your test environment, <b>production</b> is your live one, so anything that reaches live
            needs "production" typed. Then <b>Preview</b> shows the exact command without running it, and <b>Run it</b>{" "}
            makes the change. Everything is written to the history below.
          </li>
        </ol>
        <div className="guide-actions">
          <label className="field">
            <span>Your name (saved with each decision)</span>
            <input
              value={approver}
              maxLength={80}
              onChange={(event) => {
                setApprover(event.target.value);
                storeName(event.target.value);
              }}
            />
          </label>
          <button type="button" className="primary" disabled={!finished || writing} onClick={() => void write()}>
            {writing ? "Writing the report…" : memo ? "Write a new report" : "Write the report"}
          </button>
        </div>
        {memo && (
          <p className="muted small">
            A new report reads the run again. Suggestions that are still waiting are kept, not copied.
          </p>
        )}
        {!finished && <p className="muted">This run is still going. The Mayor reviews it once it's finished.</p>}
        {problem && (
          <p className="problem-inline" role="alert">
            {problem}
          </p>
        )}
      </section>
      <div className="mayor-grid">
        <section className="card memo">
          <h2>Report on {run.label}</h2>
          {memo ? (
            <>
              <p className="muted small">
                Written {clockTime(memo.created_at)}
                {memo.source === "llm" ? ` by ${memo.model ?? "the AI"}, numbers checked` : ", from the numbers only"}
              </p>
              <MarkdownView source={memo.markdown} />
            </>
          ) : (
            <p className="muted">No report yet. Press "Write the report".</p>
          )}
        </section>
        <section className="card">
          <h2>Suggestions</h2>
          {waiting.length === 0 && (
            <p className="muted">{memo ? "Nothing is waiting for you." : "They come with the report."}</p>
          )}
          {waiting.map((proposal) => (
            <Suggestion
              key={proposal.id}
              proposal={proposal}
              approver={approver}
              fromAnotherRun={proposal.run_id !== run.run_id}
              onDone={load}
              onProblem={setProblem}
            />
          ))}
          {settled.length > 0 && (
            <details className="settled">
              <summary>Earlier suggestions ({settled.length})</summary>
              {settled.map((proposal) => (
                <Suggestion
                  key={proposal.id}
                  proposal={proposal}
                  approver={approver}
                  fromAnotherRun={false}
                  onDone={load}
                  onProblem={setProblem}
                />
              ))}
            </details>
          )}
          <h2>History</h2>
          {history.length === 0 ? (
            <p className="muted">Nothing has been approved or run yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="numbers">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Who</th>
                    <th>What</th>
                    <th>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((row) => (
                    <tr key={row.id}>
                      <td>{clockTime(row.at)}</td>
                      <td>{row.actor}</td>
                      <td>
                        {ACTION_WORDS[row.action] ?? words(row.action)}
                        {row.dry_run ? " (preview)" : ""}
                      </td>
                      <td>{row.outcome === "dry_run" ? "nothing changed" : words(row.outcome)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
