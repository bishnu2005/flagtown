import { useCallback, useEffect, useState } from "react";
import { api, messageOf } from "../api";
import { clockTime, humanize } from "../format";
import { Markdown } from "../MarkdownView";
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

interface ProposalCardProps {
  proposal: Proposal;
  approver: string;
  onDone: () => Promise<void>;
  onProblem: (message: string) => void;
}

function ProposalCard({ proposal, approver, onDone, onProblem }: ProposalCardProps) {
  const [typed, setTyped] = useState("");
  const [ended, setEnded] = useState(false);
  const [reason, setReason] = useState("");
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
      await api.reject(proposal.id, { approver: who, reason: reason.trim() || null });
    });
  const execute = (dryRun: boolean) =>
    act(async () => {
      setExecution(await api.execute(proposal.id, { actor: who, dry_run: dryRun }));
    });

  const confirmed = typed.trim() === proposal.confirm_with && (!proposal.needs_experiment_ended || ended);
  return (
    <article className={`proposal status-${proposal.status}`}>
      <header>
        <h3>{proposal.title}</h3>
        <span className={`badge ${proposal.status}`}>{proposal.status}</span>
      </header>
      <p>{proposal.rationale}</p>
      <p className="muted">
        {humanize(proposal.kind)} · {proposal.environment} · risk {proposal.risk} · {proposal.reversible ? "reversible" : "not reversible"}
        {proposal.decided_by ? ` · decided by ${proposal.decided_by} ${clockTime(proposal.decided_at)}` : ""}
      </p>
      <pre className="commands">{proposal.commands.join("\n")}</pre>
      {proposal.status === "pending" && (
        <div className="actions">
          <label className="field">
            <span>
              Type <code>{proposal.confirm_with}</code> to approve
            </span>
            <input value={typed} onChange={(event) => setTyped(event.target.value)} autoComplete="off" spellCheck={false} />
          </label>
          {proposal.needs_experiment_ended && (
            <label className="check">
              <input type="checkbox" checked={ended} onChange={(event) => setEnded(event.target.checked)} />
              The experiment has been ended in the Flagsmith dashboard
            </label>
          )}
          <button type="button" className="primary" disabled={busy || !who || !confirmed} onClick={() => void approve()}>
            Approve
          </button>
          <label className="field">
            <span>Reason (optional)</span>
            <input value={reason} onChange={(event) => setReason(event.target.value)} />
          </label>
          <button type="button" disabled={busy || !who} onClick={() => void reject()}>
            Reject
          </button>
        </div>
      )}
      {proposal.status === "approved" && (
        <div className="actions">
          <button type="button" disabled={busy || !who} onClick={() => void execute(true)}>
            Dry run (change nothing)
          </button>
          <button type="button" className="primary" disabled={busy || !who} onClick={() => void execute(false)}>
            Execute
          </button>
        </div>
      )}
      {execution && (
        <div className="execution">
          <h4>{execution.dry_run ? "Dry run: these would run" : "Ran"}</h4>
          <ul>
            {execution.attempts.map((attempt, i) => (
              <li key={i}>
                <code>{attempt.command}</code> · {attempt.via} · <b>{attempt.outcome}</b>
                {attempt.detail ? ` · ${attempt.detail}` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}
      {!execution && proposal.result && (proposal.status === "executed" || proposal.status === "failed") && (
        <pre className="commands">{JSON.stringify(proposal.result, null, 2)}</pre>
      )}
    </article>
  );
}

interface MayorPanelProps {
  run: RunSummary;
}

export function MayorPanel({ run }: MayorPanelProps) {
  const [memo, setMemo] = useState<Memo | null>(null);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [approver, setApprover] = useState(storedName);
  const [writing, setWriting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(async () => {
    const found = await api.proposals(run.run_id);
    setProposals(found);
    const memoId = found.find((p) => p.memo_id)?.memo_id;
    if (memoId) setMemo(await api.memo(memoId));
    const ids = new Set(found.map((p) => p.id));
    setAudit((await api.audit(200)).filter((row) => row.proposal_id !== null && ids.has(row.proposal_id)));
  }, [run.run_id]);

  useEffect(() => {
    setMemo(null);
    setProposals([]);
    setAudit([]);
    setProblem(null);
    load().catch((error: unknown) => setProblem(messageOf(error)));
  }, [load]);

  const brief = async () => {
    setWriting(true);
    setProblem(null);
    try {
      const result = await api.brief(run.run_id);
      setMemo(result.memo);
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
      <section className="card">
        <div className="card-head">
          <h2>The Mayor</h2>
          <button type="button" className="primary" disabled={!finished || writing} onClick={() => void brief()}>
            {writing ? "Writing the memo…" : memo ? "Write a fresh memo" : "Write the memo"}
          </button>
        </div>
        <p className="muted">
          The Mayor reads this run's numbers and reasons, writes a memo around numbers computed in code, and proposes
          Flagsmith changes. Nothing runs until a person approves it.
        </p>
        {!finished && <p className="muted">The run is still going. The memo needs a finished run.</p>}
        <label className="field">
          <span>Your name (recorded with every approval)</span>
          <input
            value={approver}
            maxLength={80}
            onChange={(event) => {
              setApprover(event.target.value);
              storeName(event.target.value);
            }}
          />
        </label>
        {problem && (
          <p className="problem-inline" role="alert">
            {problem}
          </p>
        )}
      </section>
      <div className="mayor-grid">
        <section className="card memo">
          {memo ? (
            <>
              <p className="muted">
                Memo <code>{memo.memo_id}</code> · {clockTime(memo.created_at)} · narrative {humanize(memo.source)}
                {memo.model ? ` (${memo.model})` : ""}
              </p>
              <Markdown source={memo.markdown} />
            </>
          ) : (
            <p className="muted">No memo for this run yet.</p>
          )}
        </section>
        <section className="card">
          <h2>Proposals</h2>
          {proposals.length === 0 && <p className="muted">None yet. The memo comes with them.</p>}
          {proposals.map((proposal) => (
            <ProposalCard
              key={proposal.id}
              proposal={proposal}
              approver={approver}
              onDone={load}
              onProblem={setProblem}
            />
          ))}
          <h2>Audit log</h2>
          {audit.length === 0 ? (
            <p className="muted">No actions on these proposals yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="numbers">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Who</th>
                    <th>Action</th>
                    <th>Outcome</th>
                    <th>Command</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.map((row) => (
                    <tr key={row.id}>
                      <td>{clockTime(row.at)}</td>
                      <td>{row.actor}</td>
                      <td>
                        {row.action}
                        {row.dry_run ? " (dry run)" : ""}
                      </td>
                      <td>{row.outcome}</td>
                      <td>{row.command ? <code>{row.command}</code> : "—"}</td>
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
