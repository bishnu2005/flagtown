import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { allCitizens, allDecisions, api, messageOf } from "./api";
import { clean, isBlind, nice, plural } from "./format";
import { PixelIcon } from "./PixelIcon";
import { ExperimentCard } from "./panels/ExperimentCard";
import { Feed } from "./panels/Feed";
import { Header, type Choice } from "./panels/Header";
import { Inspector } from "./panels/Inspector";
import { MayorPanel } from "./panels/MayorPanel";
import { ResultsCard } from "./panels/ResultsCard";
import { openStream, type Stream } from "./socket";
import { emptyView, reduce } from "./state";
import { Progress } from "./Progress";
import { variantColor } from "./town/palette";
import { Scene } from "./town/scene";
import { Town } from "./town/Town";
import type { Citizen, Config, Health, RunSummary, Sample, ScenarioInfo } from "./types";

const BLIND_POLL_MS = 15000;

function liveBlockReason(health: Health | null): string | null {
  if (!health) return "Checking the server…";
  if (health.flagsmith.development !== "configured") return "Live runs need the Development server key in .env.";
  if (!health.llm.configured) return "Live runs need an LLM key in .env.";
  return null;
}

export function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([]);
  const [people, setPeople] = useState<Map<string, Citizen>>(() => new Map());
  const [samples, setSamples] = useState<Sample[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [choice, setChoice] = useState<Choice | null>(null);
  const [run, setRun] = useState<RunSummary | null>(null);
  const [config, setConfig] = useState<Config | null>(null);
  const [view, dispatch] = useReducer(reduce, emptyView);
  const [speed, setSpeed] = useState(2);
  const [segment, setSegment] = useState("all");
  const [picked, setPicked] = useState<string | null>(null);
  const [tab, setTab] = useState<"town" | "mayor">("town");
  const [problem, setProblem] = useState<string | null>(null);
  const [justFinished, setJustFinished] = useState<string | null>(null);
  const peopleRef = useRef(people);
  peopleRef.current = people;
  const stream = useRef<Stream | null>(null);
  const scene = useMemo(
    () =>
      new Scene((id) => {
        const person = peopleRef.current.get(id);
        return person ? { home: person.home_tile, seed: person.avatar_seed } : undefined;
      }),
    [],
  );

  const report = useCallback((error: unknown) => setProblem(messageOf(error)), []);

  const closeStream = useCallback(() => {
    stream.current?.close();
    stream.current = null;
  }, []);

  const refreshLists = useCallback(async () => {
    const [foundSamples, foundRuns] = await Promise.all([api.samples(), api.runs()]);
    setSamples(foundSamples);
    setRuns(foundRuns);
    return { foundSamples, foundRuns };
  }, []);

  const loadFinished = useCallback(
    async (runId: string) => {
      const [stats, decisions] = await Promise.all([api.stats(runId), allDecisions(runId)]);
      dispatch({ type: "loaded", stats, decisions });
      scene.reset(1);
      scene.setResidents(decisions.map((d) => d.citizen_id));
    },
    [scene],
  );

  const watch = useCallback(
    (runId: string, replay: boolean, rate: number) => {
      closeStream();
      scene.reset(replay ? rate : 1);
      dispatch({ type: "stream", mode: replay ? "replay" : "live" });
      const opened: Stream = openStream(
        runId,
        { replay, speed: rate },
        (event) => {
          dispatch({ type: "event", event });
          scene.apply(event, performance.now());
        },
        () => {
          if (stream.current !== opened) return;
          stream.current = null;
          dispatch({ type: "ended" });
          void (async () => {
            try {
              const [latest, stats] = await Promise.all([api.run(runId), api.stats(runId)]);
              setRun(latest);
              dispatch({ type: "status", status: latest.status });
              dispatch({ type: "stats", stats });
              if (!replay) {
                await refreshLists();
                if (latest.status !== "running") setJustFinished(latest.run_id);
              }
            } catch (error) {
              report(error);
            }
          })();
        },
      );
      stream.current = opened;
    },
    [closeStream, refreshLists, report, scene],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [foundHealth, foundScenarios, citizens] = await Promise.all([api.health(), api.scenarios(), allCitizens()]);
        const { foundSamples, foundRuns } = await refreshLists();
        if (cancelled) return;
        setHealth(foundHealth);
        setScenarios(foundScenarios);
        setPeople(new Map(citizens.map((c) => [c.citizen_id, c])));
        const sampleIds = new Set(foundSamples.map((sample) => sample.run_id));
        const yours = foundRuns.filter((r) => r.mode === "live" && !sampleIds.has(r.run_id));
        const running = yours.find((r) => r.status === "running");
        if (running) setChoice({ runId: running.run_id, source: "run" });
        else if (yours[0]) setChoice({ runId: yours[0].run_id, source: "run" });
        else if (foundSamples[0]) setChoice({ runId: foundSamples[0].run_id, source: "sample" });
      } catch (error) {
        if (!cancelled) report(error);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshLists, report]);

  useEffect(() => {
    if (!choice) return;
    let cancelled = false;
    closeStream();
    setPicked(null);
    setRun(null);
    setJustFinished(null);
    (async () => {
      try {
        const summary = choice.source === "sample" ? await api.importSample(choice.runId) : await api.run(choice.runId);
        const found = await api.config(summary.scenario);
        if (cancelled) return;
        dispatch({ type: "select", runId: summary.run_id, status: summary.status });
        setRun(summary);
        setConfig(found);
        if (isBlind(summary)) return;
        if (summary.status === "running") watch(summary.run_id, false, 1);
        else await loadFinished(summary.run_id);
      } catch (error) {
        if (!cancelled) report(error);
      }
    })();
    return () => {
      cancelled = true;
      closeStream();
    };
  }, [choice, closeStream, loadFinished, report, watch]);

  useEffect(() => {
    if (!run || !isBlind(run)) return;
    const runId = run.run_id;
    const timer = window.setInterval(() => {
      api
        .run(runId)
        .then(async (latest) => {
          if (isBlind(latest)) {
            setRun(latest);
            return;
          }
          setRun(latest);
          dispatch({ type: "status", status: latest.status });
          await loadFinished(runId);
          await refreshLists();
          setJustFinished(runId);
        })
        .catch(report);
    }, BLIND_POLL_MS);
    return () => window.clearInterval(timer);
  }, [run, loadFinished, refreshLists, report]);

  const startLive = async (scenarioKey: string, size: number) => {
    try {
      const started = await api.startRun({ environment: "development", population_size: size, mode: "live", scenario: scenarioKey });
      await refreshLists();
      setChoice({ runId: started.run_id, source: "run" });
    } catch (error) {
      report(error);
    }
  };

  const stopRun = async () => {
    if (!run) return;
    try {
      await api.stopRun(run.run_id);
    } catch (error) {
      report(error);
    }
  };

  const stopReplay = async () => {
    closeStream();
    dispatch({ type: "ended" });
    if (run) {
      try {
        await loadFinished(run.run_id);
      } catch (error) {
        report(error);
      }
    }
  };

  const order = useMemo(() => config?.experiment.variants.map((v) => v.value) ?? [], [config]);
  const allHomes = useMemo(() => new Set([...people.values()].map((p) => `${p.home_tile[0]},${p.home_tile[1]}`)), [people]);
  const stallName = clean(scenarios.find((s) => s.key === run?.scenario)?.name ?? "");
  const nameOf = (id: string) => view.names[id] ?? people.get(id)?.name ?? id;
  const settled = picked !== null && view.feed.some((entry) => entry.citizenId === picked);
  const idle = run !== null && view.streaming === null && run.status !== "running";

  return (
    <div className="app">
      <Header
        samples={samples}
        runs={runs}
        choice={choice}
        onChoose={setChoice}
        run={run}
        streaming={view.streaming}
        speed={speed}
        onSpeed={setSpeed}
        onReplay={() => run && watch(run.run_id, true, speed)}
        onStopReplay={() => void stopReplay()}
        onStopRun={() => void stopRun()}
        scenarios={scenarios}
        defaultScenario={run?.scenario ?? null}
        liveBlocked={liveBlockReason(health)}
        onStartLive={startLive}
      />
      {(problem || view.failure) && (
        <div className="problem" role="alert">
          <span>{problem ?? view.failure}</span>
          <button
            type="button"
            className="quiet"
            onClick={() => {
              setProblem(null);
              dispatch({ type: "dismiss" });
            }}
          >
            Dismiss
          </button>
        </div>
      )}
      <nav className="tabs" aria-label="Views">
        <button type="button" className={tab === "town" ? "active" : ""} onClick={() => setTab("town")}>
          Town
        </button>
        <button type="button" className={tab === "mayor" ? "active" : ""} onClick={() => setTab("mayor")} disabled={!run}>
          Mayor
        </button>
      </nav>
      {run && justFinished === run.run_id && tab === "town" && (
        <div className="notice">
          <span>
            <b>{run.label} is finished.</b> The Mayor can review it and suggest what to do next.
          </span>
          <button
            type="button"
            className="primary"
            onClick={() => {
              setJustFinished(null);
              setTab("mayor");
            }}
          >
            Go to the Mayor
          </button>
        </div>
      )}
      {!run || !config ? (
        <main className="empty">
          <p className="muted">{choice ? "Loading the run…" : "No runs yet. Press New run to start one."}</p>
        </main>
      ) : tab === "mayor" ? (
        <MayorPanel run={run} />
      ) : isBlind(run) ? (
        <main className="town-layout">
          <section className="card blind">
            <h2>
              {run.label}: {run.status === "running" ? "the official run is going" : "this official run stopped before the end"}
            </h2>
            <Progress done={run.counts.decided ?? run.counts.citizens ?? 0} total={run.population_size} />
            <p>
              To keep the experiment fair, FlagTown shows a Production run's results only once every citizen has visited.
              That rule was written down before the run started, so nobody can stop early on a lucky lead.
            </p>
            <p className="muted small">
              {run.status === "running"
                ? "This page checks again every 15 seconds and shows the results when the run is done."
                : "Its results stay hidden: a run that never finished isn't a result."}
            </p>
          </section>
          <aside className="side">
            <ExperimentCard config={config} run={run} />
          </aside>
        </main>
      ) : (
        <main className="town-layout">
          <section className="stage">
            <div className="stage-frame">
              <Town
                scene={scene}
                order={order}
                stallName={stallName}
                allHomes={allHomes}
                selected={picked}
                onPick={setPicked}
                label={`${stallName}: citizens walk to the stall, read the version Flagsmith gave them, and decide.`}
              />
              {idle && (
                <div className="stage-overlay">
                  <button type="button" className="primary big" onClick={() => watch(run.run_id, true, speed)}>
                    Watch the visits ({speed}× speed)
                  </button>
                  <span>{plural(view.feed.length, "citizen")} visited in {run.label}.</span>
                </div>
              )}
            </div>
            <div className="legend">
              {config.experiment.variants.map((variant) => (
                <span key={variant.value}>
                  <i className="swatch" style={{ background: variantColor(variant.value, order) }} /> flag: saw{" "}
                  {nice(variant.value)}
                </span>
              ))}
              <span>
                <PixelIcon kind="reading" /> reading
              </span>
              <span>
                <PixelIcon kind="added" /> bought
              </span>
              <span>
                <PixelIcon kind="left" /> left
              </span>
              {view.streaming && <span className="live-dot">{view.streaming === "live" ? "Live" : `Replaying at ${speed}×`}</span>}
            </div>
            <Feed entries={view.feed} nameOf={nameOf} order={order} selected={picked} onPick={setPicked} />
          </section>
          <aside className="side">
            {picked && (
              <Inspector
                runId={run.run_id}
                citizenId={picked}
                person={people.get(picked)}
                settled={settled}
                order={order}
                onClose={() => setPicked(null)}
              />
            )}
            <ResultsCard
              run={run}
              stats={view.stats}
              official={view.official}
              variants={config.experiment.variants}
              segments={config.segments}
              segment={segment}
              onSegment={setSegment}
            />
            <ExperimentCard config={config} run={run} />
          </aside>
        </main>
      )}
    </div>
  );
}
