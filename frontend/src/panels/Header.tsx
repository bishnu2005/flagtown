import { useState } from "react";
import { clean, clockTime, isBlind, nice, plural } from "../format";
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

function runLine(run: RunSummary): string {
  const state = run.status === "completed" ? "" : ` · ${run.status}`;
  return `${run.label} · ${nice(run.environment)} · ${plural(run.population_size, "citizen")} · ${clockTime(run.started_at ?? run.created_at)}${state}`;
}

export function Header(props: HeaderProps) {
  const { samples, runs, choice, run, streaming } = props;
  const sampleIds = new Set(samples.map((s) => s.run_id));
  const yours = runs.filter((r) => r.mode === "live" && !sampleIds.has(r.run_id));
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
        <label className="field grow">
          <span>Run</span>
          <select
            value={choice ? `${choice.source}:${choice.runId}` : ""}
            onChange={(event) => {
              const [source, ...rest] = event.target.value.split(":");
              props.onChoose({ source: source as Choice["source"], runId: rest.join(":") });
            }}
          >
            {!choice && <option value="">Choose a run</option>}
            {yours.length > 0 && (
              <optgroup label="Your runs">
                {yours.map((r) => (
                  <option key={r.run_id} value={`run:${r.run_id}`}>
                    {runLine(r)}
                  </option>
                ))}
              </optgroup>
            )}
            {samples.length > 0 && (
              <optgroup label="Recordings that come with FlagTown">
                {samples.map((s) => (
                  <option key={s.run_id} value={`sample:${s.run_id}`}>
                    {s.label} · {plural(s.population_size, "citizen")}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        {run && !running && !isBlind(run) && (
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
                Stop
              </button>
            ) : (
              <button type="button" className="primary" onClick={props.onReplay}>
                Watch it again
              </button>
            )}
          </>
        )}
        {running && run?.environment !== "production" && (
          <button type="button" onClick={props.onStopRun}>
            Stop the run
          </button>
        )}
        <button type="button" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
          New run
        </button>
      </div>
      {open && (
        <div className="new-run">
          <p>
            Sends real AI citizens through your Flagsmith <b>Development</b> environment: Flagsmith picks each one's
            version, they read it and decide, and their visits are recorded.
          </p>
          <label className="field">
            <span>What to test</span>
            <select value={chosenScenario} onChange={(event) => setScenario(event.target.value)}>
              {props.scenarios.map((s) => (
                <option key={s.key} value={s.key}>
                  {clean(s.name)}: {clean(s.experiment)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>How many citizens</span>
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
