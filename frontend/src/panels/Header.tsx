import { useState } from "react";
import { clockTime, plural } from "../format";
import type { RunSummary, Sample, ScenarioInfo } from "../types";

export interface Choice {
  runId: string;
  source: "sample" | "run";
}

export const SPEEDS = [0.5, 1, 2, 4, 8];

interface HeaderProps {
  samples: Sample[];
  runs: RunSummary[];
  choice: Choice | null;
  onChoose: (choice: Choice) => void;
  run: RunSummary | null;
  streaming: "live" | "replay" | null;
  speed: number;
  onSpeed: (speed: number) => void;
  onReplay: () => void;
  onStopReplay: () => void;
  onStopRun: () => void;
  scenarios: ScenarioInfo[];
  defaultScenario: string | null;
  liveBlocked: string | null;
  onStartLive: (scenario: string, size: number) => Promise<void>;
}

function sampleLabel(sample: Sample): string {
  return `Recorded run · ${plural(sample.population_size, "citizen")} · ${sample.environment} · ${clockTime(sample.started_at)}`;
}

function runLabel(run: RunSummary): string {
  return `${run.run_id} · ${run.status} · ${plural(run.population_size, "citizen")}`;
}

export function Header(props: HeaderProps) {
  const { samples, runs, choice, run, streaming } = props;
  const sampleIds = new Set(samples.map((s) => s.run_id));
  const liveRuns = runs.filter((r) => r.mode === "live" && !sampleIds.has(r.run_id));
  const [open, setOpen] = useState(false);
  const [scenario, setScenario] = useState<string>("");
  const [size, setSize] = useState(20);
  const [starting, setStarting] = useState(false);
  const chosenScenario = scenario || props.defaultScenario || props.scenarios[0]?.key || "";
  const running = run?.status === "running";

  const start = async () => {
    setStarting(true);
    try {
      await props.onStartLive(chosenScenario, size);
      setOpen(false);
    } finally {
      setStarting(false);
    }
  };

  return (
    <header className="header">
      <div className="brand">
        <span className="brand-name">FlagTown</span>
        <span className="brand-line">A/B tests tell you which version won. FlagTown tells you why, before you have traffic.</span>
      </div>
      <div className="controls">
        <label className="field">
          <span>Run</span>
          <select
            value={choice ? `${choice.source}:${choice.runId}` : ""}
            onChange={(event) => {
              const [source, ...rest] = event.target.value.split(":");
              props.onChoose({ source: source as Choice["source"], runId: rest.join(":") });
            }}
          >
            {!choice && <option value="">Choose a run</option>}
            {samples.length > 0 && (
              <optgroup label="Committed recordings">
                {samples.map((s) => (
                  <option key={s.run_id} value={`sample:${s.run_id}`}>
                    {sampleLabel(s)}
                  </option>
                ))}
              </optgroup>
            )}
            {liveRuns.length > 0 && (
              <optgroup label="Live runs on this machine">
                {liveRuns.map((r) => (
                  <option key={r.run_id} value={`run:${r.run_id}`}>
                    {runLabel(r)}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        {run && !running && (
          <>
            <label className="field">
              <span>Speed</span>
              <select value={props.speed} onChange={(event) => props.onSpeed(Number(event.target.value))}>
                {SPEEDS.map((s) => (
                  <option key={s} value={s}>
                    {s}×
                  </option>
                ))}
              </select>
            </label>
            {streaming === "replay" ? (
              <button type="button" onClick={props.onStopReplay}>
                Stop replay
              </button>
            ) : (
              <button type="button" className="primary" onClick={props.onReplay}>
                Replay the visits
              </button>
            )}
          </>
        )}
        {running && (
          <button type="button" onClick={props.onStopRun}>
            Stop run
          </button>
        )}
        <button type="button" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
          New live run
        </button>
      </div>
      {open && (
        <div className="new-run">
          <p>
            Starts a live run in <b>Development</b>: real Flagsmith assignments and events, and a real
            LLM call per citizen.
          </p>
          <label className="field">
            <span>Scenario</span>
            <select value={chosenScenario} onChange={(event) => setScenario(event.target.value)}>
              {props.scenarios.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.name} · {s.experiment}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Citizens</span>
            <input
              type="number"
              min={1}
              max={400}
              value={size}
              onChange={(event) => setSize(Math.max(1, Math.min(400, Number(event.target.value) || 1)))}
            />
          </label>
          <button
            type="button"
            className="primary"
            disabled={Boolean(props.liveBlocked) || starting || !chosenScenario}
            onClick={() => void start()}
          >
            {starting ? "Starting…" : "Start"}
          </button>
          {props.liveBlocked && <p className="muted">{props.liveBlocked}</p>}
        </div>
      )}
    </header>
  );
}
