"""RunManager: starts, streams, stops, pauses, resumes and records simulation runs (B12, D-017).

- One active run per environment at a time.
- Citizens are spawned every SIM_SPAWN_INTERVAL_MS, each as its own task.
- `stats.updated` goes out about every 2 s.
- Stop: no more spawning, the citizens already in flight finish, then the run ends `stopped`
  with no task left behind.
- End of run: wait for every citizen, flush Flagsmith events, then mark it
  `completed`/`stopped`/`paused`/`failed`, write run.json and the DB row, and close the stream.
- Budget (D-017):
  - A live run refuses to start if its token estimate won't fit LLM_DAILY_TOKEN_BUDGET.
  - If the allowance runs out mid-run, the run ends `paused`. `resume()` continues it under
    the same run id, retrying the citizens that were cut off.
  - A resume is refused if the model or prompt has changed.
- Integrity (A6): mock runs (and the mock provider) are refused outside Development, before
  anything is created.
- World flags (B12): each run polls its environment's festival banner while it's active. A
  change becomes a `world.flags_changed` event and is recorded in run.json.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog

from flagtown import git_sha
from flagtown.agents.citizen_schema import Decider
from flagtown.agents.llm import LLMClient, TokenBudget
from flagtown.agents.mock import mock_decider_for
from flagtown.agents.prompt import render_fingerprint
from flagtown.config import FLAGSMITH_ENVS, Settings
from flagtown.core.clock import iso_now
from flagtown.core.errors import FlagTownError, IntegrityError
from flagtown.core.events import EventBus, RunChannel
from flagtown.core.ids import new_run_id
from flagtown.core.redact import mask_secrets
from flagtown.core.scenario import Scenario
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import FlagsmithGateway, GatewayRegistry
from flagtown.flags.world import WorldPoller, WorldState
from flagtown.personas.generator import DEFAULT_PATH, load_personas
from flagtown.personas.schema import Persona
from flagtown.scenarios import ScenarioPack, get_scenario
from flagtown.scenarios import available as available_scenarios
from flagtown.sim.engine import RunContext, visit
from flagtown.sim.realism import bundle_word, realism_report
from flagtown.sim.replay import find_recording
from flagtown.sim.stats import Outcome, compute_stats
from flagtown.store.models import RunRow
from flagtown.store.repo import Repo

log = structlog.get_logger("flagtown.runs")

DeciderFactory = Callable[[str, str, Settings], Decider]
EST_TOKENS_PER_CITIZEN = 800  # measured ≈650 with qwen3.8-27b (D-019), plus room for repairs


class RunConflict(FlagTownError):
    code = "run_conflict"
    status_code = 409


class RunNotFound(FlagTownError):
    code = "run_not_found"
    status_code = 404


class BudgetExceeded(FlagTownError):
    code = "budget_exceeded"
    status_code = 409


@dataclass
class Run:
    run_id: str
    environment: str
    mode: str
    population_size: int
    spawn_interval_ms: int
    people: list[Persona]
    channel: RunChannel
    gateway: FlagsmithGateway
    decider: Decider
    scenario: Scenario
    status: str = "running"
    created_at: str = field(default_factory=iso_now)
    started_at: str | None = None
    ended_at: str | None = None
    error: str | None = None
    resumed: bool = False
    budget_hit: bool = False
    flushed: bool = False  # every Flagsmith event delivered before the run ended (B8)
    budgets: dict[str, int] = field(default_factory=dict)  # citizen_id → ₹, for the stats
    world: WorldPoller | None = None
    world_initial: dict[str, Any] | None = None
    world_changes: list[dict[str, Any]] = field(default_factory=list)
    flagsmith_experiment: dict[str, Any] | None = None  # the experiment its citizens entered
    outcomes: list[Outcome] = field(default_factory=list)
    inflight: set[asyncio.Task[None]] = field(default_factory=set)
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task[None] | None = None

    def stats(self, segment: str | None = None) -> dict[str, Any]:
        return compute_stats(
            self.outcomes, segment=segment, variants=self.scenario.variants, budgets=self.budgets
        )

    def info(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "scenario": self.scenario.key,
            "environment": self.environment,
            "mode": self.mode,
            "status": self.status,
            "population_size": self.population_size,
            "model": self.decider.model,
            "prompt_version": self.decider.prompt_version,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
        }


def never_answered(outcome: Outcome) -> bool:
    """A citizen the AI never answered, so a resume may retry them (D-038, D-043): cut off by a
    token budget, or refused by the provider (HTTP 429 on every attempt). A model that answered
    badly (invalid, over budget) stays an error: errors are never turned into decisions."""
    if outcome.status != "error":
        return False
    if outcome.error_stage == "budget":
        return True
    message = outcome.error_message or ""
    return (
        outcome.error_stage == "decide"
        and message.startswith("LLM unavailable after")
        and ": 429" in message
    )


def persona_file_sha256(path: Path = DEFAULT_PATH) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RunManager:
    def __init__(
        self,
        settings: Settings,
        *,
        repo: Repo,
        bus: EventBus | None = None,
        gateways: GatewayRegistry | None = None,
        personas: list[Persona] | None = None,
        decider_factory: DeciderFactory | None = None,
        mock_gateway_factory: Callable[[str], FlagsmithGateway] | None = None,
        scenario: ScenarioPack | None = None,
        stats_interval_s: float = 2.0,
        mock_latency: tuple[float, float] = (0.05, 0.25),
        llm: LLMClient | None = None,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.bus = bus or EventBus()
        self.gateways = gateways or GatewayRegistry(settings)
        self.scenario: ScenarioPack = scenario or get_scenario(settings.scenario)
        self.stats_interval_s = stats_interval_s
        self.mock_latency = mock_latency
        self.llm = llm or LLMClient(
            settings, budget=TokenBudget(settings.llm_daily_token_budget, repo.tokens_used_today)
        )
        self._people = personas
        self._custom_decider = decider_factory
        self._mock_gateway = mock_gateway_factory or (
            lambda env: FakeGateway(env, experiment_flag=settings.flagsmith_experiment_flag)
        )
        self._active: dict[str, Run] = {}
        self._runs: dict[str, Run] = {}
        self._render_shas: dict[str, str] = {}

    # ------------------------------------------------------------------ lookup

    @property
    def people(self) -> list[Persona]:
        if self._people is None:
            self._people = load_personas()
        return self._people

    def render_sha256(self, scenario: ScenarioPack) -> str:
        """Hash of exactly what every citizen is sent in this scenario (D-024), once per process."""
        if scenario.key not in self._render_shas:
            self._render_shas[scenario.key] = render_fingerprint(self.people, scenario)
        return self._render_shas[scenario.key]

    @property
    def prompt_render_sha256(self) -> str:
        return self.render_sha256(self.scenario)

    def _pack(self, key: str) -> ScenarioPack:
        if key not in available_scenarios():
            raise FlagTownError(
                f"unknown scenario {key!r}; available: {', '.join(available_scenarios())}",
                code="bad_request",
                status_code=400,
            )
        return get_scenario(key)

    def scenario_for(self, run_id: str) -> ScenarioPack:
        """The pack a stored run used (the default one for runs from before D-030)."""
        run = self._runs.get(run_id)
        if run is not None:
            return run.scenario
        row = self.repo.get_run(run_id)
        key = row.scenario if row is not None else self.scenario.key
        return get_scenario(key) if key in available_scenarios() else self.scenario

    def recorded_meta(self, run_id: str) -> dict[str, Any]:
        """The run's run.json, or {} if it hasn't been written."""
        path = Path(self.settings.runs_dir) / run_id / "run.json"
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    @property
    def budgets(self) -> dict[str, int]:
        return {p.citizen_id: p.traits.budget_inr for p in self.people}

    def world_poller(self, environment: str) -> WorldPoller | None:
        """The active run's poller in this environment (GET /api/world reads it)."""
        run = self._active.get(environment)
        return run.world if run is not None else None

    def replay_path(self, run_id: str) -> Path:
        """The recording to replay: runs/ first, then the committed samples (fresh clones)."""
        return find_recording(Path(self.settings.runs_dir), run_id)

    def recording_path(self, run_id: str) -> Path:
        return Path(self.settings.runs_dir) / run_id / "events.jsonl"

    def get(self, run_id: str) -> Run | None:
        return self._runs.get(run_id)

    def active(self) -> list[Run]:
        return list(self._active.values())

    # ------------------------------------------------------------------ deciders and budget

    def _decider_for(self, mode: str, environment: str, scenario: ScenarioPack) -> Decider:
        if self._custom_decider is not None:
            return self._custom_decider(mode, environment, self.settings)
        if mode == "mock" or self.settings.llm_provider == "mock":
            return mock_decider_for(scenario, environment, latency=self.mock_latency)  # A6 checks
        from flagtown.agents.citizen import LLMDecider

        return LLMDecider(self.settings, environment, self.llm, scenario)

    def _check_budget(self, decider: Decider, citizens: int) -> None:
        if getattr(decider, "is_mock", False):
            return
        self.llm.budget.refresh()
        remaining = self.llm.budget.remaining()
        needed = citizens * EST_TOKENS_PER_CITIZEN
        if remaining is not None and needed > remaining:
            raise BudgetExceeded(
                f"This run needs about {needed:,} LLM tokens ({citizens} citizens × "
                f"{EST_TOKENS_PER_CITIZEN}), but only {remaining:,} of today's "
                f"{self.settings.llm_daily_token_budget:,} are left (LLM_DAILY_TOKEN_BUDGET). "
                "Use fewer citizens, or wait for tomorrow (UTC)."
            )

    def _check_start(self, environment: str, mode: str) -> None:
        if environment not in FLAGSMITH_ENVS:
            raise FlagTownError(
                f"unknown environment {environment!r}", code="bad_request", status_code=400
            )
        if mode not in ("live", "mock"):
            raise FlagTownError(f"unknown mode {mode!r}", code="bad_request", status_code=400)
        if mode == "mock" and environment != "development":
            raise IntegrityError(
                f"Mock runs are for tests and offline development only; {environment} accepts "
                "live runs only (A6)."
            )
        if environment in self._active:
            raise RunConflict(
                f"A run is already active in {environment}: "
                f"{self._active[environment].run_id}. Stop it first."
            )

    # ------------------------------------------------------------------ control

    async def start(
        self,
        environment: str,
        population_size: int,
        mode: str,
        *,
        spawn_interval_ms: int | None = None,
        scenario: str | None = None,
    ) -> Run:
        self._check_start(environment, mode)
        if not 1 <= population_size <= len(self.people):
            raise FlagTownError(
                f"population_size must be 1–{len(self.people)}", code="bad_request", status_code=400
            )
        pack = self.scenario if scenario is None else self._pack(scenario)
        decider = self._decider_for(mode, environment, pack)
        self._check_budget(decider, population_size)
        gateway = (
            self._mock_gateway(environment) if mode == "mock" else self.gateways.get(environment)
        )

        experiment = (
            await asyncio.to_thread(self.experiment_in, environment, pack)
            if mode == "live"
            else None
        )
        if (
            environment == "production"
            and mode == "live"
            and experiment is None
            and self.settings.flagsmith_admin_api_key is not None
        ):
            raise FlagTownError(  # Run 10: 400 citizens turned away, nothing measured (D-042)
                f"No experiment is running on {pack.experiment.flag} in Production, so every "
                "citizen would be turned away. Run `flagtown provision --env production "
                "--confirm-environment production` first.",
                code="no_experiment",
                status_code=409,
            )
        run_id = new_run_id(environment)
        folder = Path(self.settings.runs_dir) / run_id
        folder.mkdir(parents=True, exist_ok=True)
        run = Run(
            run_id=run_id,
            environment=environment,
            mode=mode,
            population_size=population_size,
            spawn_interval_ms=self.settings.sim_spawn_interval_ms
            if spawn_interval_ms is None
            else spawn_interval_ms,
            people=self.people[:population_size],
            channel=self.bus.open(run_id, folder / "events.jsonl"),
            gateway=gateway,
            decider=decider,
            scenario=pack,
            budgets=self.budgets,
            flagsmith_experiment=experiment,
        )
        self.repo.create_run(
            RunRow(
                run_id=run_id,
                environment=environment,
                mode=mode,
                scenario=pack.key,
                status=run.status,
                population_size=population_size,
                model=decider.model,
                temperature=decider.temperature,
                prompt_version=decider.prompt_version,
                prompt_sha256=decider.prompt_sha256,
                persona_sha256=persona_file_sha256(),
                git_sha=git_sha(),
                created_at=run.created_at,
            )
        )
        return self._launch(run)

    async def resume(self, run_id: str, *, spawn_interval_ms: int | None = None) -> Run:
        row = self.repo.get_run(run_id)
        if row is None:
            raise RunNotFound(f"No run {run_id}.")
        unanswered = any(never_answered(o) for o in self.repo.outcomes(run_id))
        if row.status not in ("paused", "stopped") and not (
            row.status == "completed" and unanswered
        ):
            raise RunConflict(
                f"{run_id} is {row.status}; only paused or stopped runs, or completed runs with "
                "citizens the AI never answered, can resume."
            )
        self._check_start(row.environment, row.mode)
        pack = self.scenario_for(run_id)
        decider = self._decider_for(row.mode, row.environment, pack)
        if (decider.model, decider.prompt_sha256) != (row.model, row.prompt_sha256):
            raise IntegrityError(
                f"{run_id} ran with model {row.model} and prompt {str(row.prompt_sha256)[:12]}…; "
                f"now it would be {decider.model} / {str(decider.prompt_sha256)[:12]}…. "
                "Start a new run instead of mixing them (A6)."
            )
        recorded = self.recorded_meta(run_id).get("prompt_render_sha256")
        if recorded != self.render_sha256(pack):
            raise IntegrityError(
                f"{run_id}'s citizens were sent differently worded prompts (render fingerprint "
                f"{str(recorded)[:12]}…, now {self.render_sha256(pack)[:12]}…). "
                "Start a new run instead of mixing them (A6)."
            )
        previous = self.repo.outcomes(run_id)
        kept = [o for o in previous if not never_answered(o)]
        done = {o.citizen_id for o in kept}
        todo = [p for p in self.people[: row.population_size] if p.citizen_id not in done]
        self._check_budget(decider, len(todo))
        gateway = (
            self._mock_gateway(row.environment)
            if row.mode == "mock"
            else self.gateways.get(row.environment)
        )
        run = Run(
            run_id=run_id,
            environment=row.environment,
            mode=row.mode,
            population_size=row.population_size,
            spawn_interval_ms=self.settings.sim_spawn_interval_ms
            if spawn_interval_ms is None
            else spawn_interval_ms,
            people=todo,
            channel=self.bus.open(run_id, self.recording_path(run_id)),
            gateway=gateway,
            decider=decider,
            scenario=pack,
            created_at=row.created_at,
            resumed=True,
            budgets=self.budgets,
            world_initial=self.recorded_meta(run_id).get("world", {}).get("initial"),
            world_changes=list(self.recorded_meta(run_id).get("world", {}).get("changes", [])),
            flagsmith_experiment=self.recorded_meta(run_id).get("flagsmith_experiment"),
            outcomes=kept,
        )
        self.repo.update_run(run_id, status="running", ended_at=None)
        log.info("run.resume", run_id=run_id, remaining=len(todo))
        return self._launch(run)

    def experiment_in(self, environment: str, pack: ScenarioPack) -> dict[str, Any] | None:
        """The open Flagsmith experiment a live run's citizens will enter (D-040), or None when
        there's no Admin API access. Recorded in run.json so results are read from exactly it."""
        if self.settings.flagsmith_admin_api_key is None:
            return None
        from flagtown.flags.admin import AdminApi
        from flagtown.flags.experiments import open_experiment

        try:
            api = AdminApi(self.settings)
            try:
                key = api.environment_key(environment.capitalize())
                found = (
                    open_experiment(
                        api.experiments(key), pack.experiment.flag, pack.experiment.name
                    )
                    if key
                    else None
                )
            finally:
                api.close()
        except Exception as exc:  # never block a run on a bookkeeping lookup
            log.warning("run.experiment_lookup_failed", error=mask_secrets(str(exc))[:200])
            return None
        return {"id": found.get("id"), "name": found.get("name")} if found else None

    def _launch(self, run: Run) -> Run:
        run.channel.stats_provider = run.stats
        run.channel.state = run.info()
        self._write_run_json(run)
        self._active[run.environment] = run
        self._runs[run.run_id] = run
        run.task = asyncio.create_task(self._execute(run), name=f"run:{run.run_id}")
        log.info(
            "run.start",
            run_id=run.run_id,
            environment=run.environment,
            mode=run.mode,
            population=run.population_size,
            resumed=run.resumed,
        )
        return run

    async def stop(self, run_id: str) -> Run:
        run = self._runs.get(run_id)
        if run is None or run.task is None or run.task.done():
            raise (
                RunConflict(f"{run_id} is not running.")
                if run
                else RunNotFound(f"No run {run_id}.")
            )
        run.status = "stopping"
        run.channel.state = run.info()
        run.stop_event.set()
        return run

    async def wait(self, run_id: str) -> Run:
        run = self._runs[run_id]
        if run.task is not None:
            await asyncio.shield(run.task)
        return run

    async def shutdown(self) -> None:
        for run in self.active():
            with contextlib.suppress(FlagTownError):
                await self.stop(run.run_id)
        for run in list(self._runs.values()):
            if run.task is not None and not run.task.done():
                with contextlib.suppress(Exception):
                    await run.task
        with contextlib.suppress(Exception):
            await self.llm.aclose()

    # ------------------------------------------------------------------ execution

    async def _visit_and_store(self, run: Run, ctx: RunContext, persona: Persona) -> None:
        outcome = await visit(ctx, persona)
        run.outcomes = [o for o in run.outcomes if o.citizen_id != outcome.citizen_id] + [outcome]
        if outcome.error_stage == "budget":
            run.budget_hit = True
            run.stop_event.set()  # stop spawning; the run pauses and can resume later
        try:
            self.repo.add_outcome(run.run_id, outcome)
        except Exception:
            log.exception("run.persist_failed", run_id=run.run_id, citizen_id=persona.citizen_id)

    async def _stats_loop(self, run: Run) -> None:
        while True:
            await asyncio.sleep(self.stats_interval_s)
            run.channel.emit("stats.updated", run.stats())

    async def _start_world(self, run: Run) -> None:
        poller = WorldPoller(
            run.environment,
            run.gateway,
            self.settings.world_poll_interval_s,
            on_change=lambda old, new: self._world_changed(run, old, new),
        )
        run.world = poller
        try:
            state = await poller.poll_once()
            if run.world_initial is None:
                run.world_initial = state.to_json()
        except Exception as exc:  # the run doesn't need the banner; the loop keeps trying
            log.warning("world.first_poll_failed", run_id=run.run_id, error=type(exc).__name__)
        poller.start()

    def _world_changed(self, run: Run, old: WorldState, new: WorldState) -> None:
        run.world_changes.append(
            {
                "ts": new.updated_at,
                "festival_banner": new.banner_json(),
                "previous": old.banner_json(),
            }
        )
        run.channel.emit("world.flags_changed", {"festival_banner": new.banner_json()})
        if run.environment != "development":
            log.warning(
                "world.changed_during_run",
                run_id=run.run_id,
                environment=run.environment,
                **new.banner_json(),
            )

    async def _execute(self, run: Run) -> None:
        channel = run.channel
        run.started_at = run.started_at or iso_now()
        run.channel.state = run.info()
        self.repo.update_run(run.run_id, started_at=run.started_at)
        channel.emit(
            "run.started",
            {
                "environment": run.environment,
                "population_size": run.population_size,
                "mode": run.mode,
                "model": run.decider.model,
                "prompt_version": run.decider.prompt_version,
                **({"resumed": True, "remaining": len(run.people)} if run.resumed else {}),
            },
        )
        ctx = RunContext(
            run.run_id,
            run.environment,
            channel,
            run.gateway,
            run.decider,
            run.scenario,
            run.scenario.experiment.metric_event,
        )
        stats_task = asyncio.create_task(self._stats_loop(run), name=f"stats:{run.run_id}")
        await self._start_world(run)
        try:
            for index, persona in enumerate(run.people):
                if run.stop_event.is_set():
                    break
                task = asyncio.create_task(self._visit_and_store(run, ctx, persona))
                run.inflight.add(task)
                task.add_done_callback(run.inflight.discard)
                if index < len(run.people) - 1 and run.spawn_interval_ms > 0:
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(run.stop_event.wait(), run.spawn_interval_ms / 1000)
            if run.inflight:
                await asyncio.gather(*list(run.inflight))
            await run.gateway.flush()  # B8: no buffered event is left behind
            run.flushed = True
            if run.budget_hit:
                run.status = "paused"
            else:
                run.status = "stopped" if run.stop_event.is_set() else "completed"
        except Exception as exc:
            run.status = "failed"
            run.error = mask_secrets(str(exc) or type(exc).__name__)[:500]
            log.exception("run.failed", run_id=run.run_id)
            for task in list(run.inflight):
                task.cancel()
            await asyncio.gather(*list(run.inflight), return_exceptions=True)
        finally:
            stats_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await stats_task
            if run.world is not None:
                await run.world.stop()
            run.ended_at = iso_now()
            stats = run.stats()
            channel.emit("stats.updated", stats)
            if run.status == "failed":
                channel.emit("run.failed", {"message": run.error})
            else:
                if run.status == "paused":
                    run.error = "LLM token allowance ran out; resume the run to finish it"
                channel.emit("run.completed", {"totals": stats["totals"], "status": run.status})
            channel.state = run.info()
            self.repo.update_run(
                run.run_id,
                status=run.status,
                ended_at=run.ended_at,
                totals_json=json.dumps(stats["totals"]),
                error=run.error,
            )
            self._write_run_json(run, totals=stats["totals"])
            channel.close()
            if run.mode == "mock":
                await run.gateway.close()
            self._active.pop(run.environment, None)
            log.info("run.end", run_id=run.run_id, status=run.status, **stats["totals"])

    def _write_run_json(self, run: Run, totals: dict[str, Any] | None = None) -> None:
        meta = {
            **run.info(),
            "scenario": run.scenario.key,
            "config": {
                "spawn_interval_ms": run.spawn_interval_ms,
                "stats_interval_s": self.stats_interval_s,
                "metric_event": run.scenario.experiment.metric_event,
                "experiment_flag": run.scenario.experiment.flag,
                "llm_provider": self.settings.llm_provider,
                "llm_max_tokens": self.settings.llm_max_tokens,
                "llm_reasoning_effort": self.settings.llm_reasoning_effort,
            },
            "temperature": run.decider.temperature,
            "prompt_sha256": run.decider.prompt_sha256,
            "prompt_render_sha256": self.render_sha256(run.scenario),
            "scenario_sha256": run.scenario.sha256,
            "persona_file": DEFAULT_PATH.name,
            "persona_sha256": persona_file_sha256(),
            "git_sha": git_sha(),
            "resumed": run.resumed,
            "flushed": run.flushed,
            "error": run.error,
            "world": {"initial": run.world_initial, "changes": run.world_changes},
            "flagsmith_experiment": run.flagsmith_experiment,
            "totals": totals or {},
            "realism": realism_report(  # variant-blind (D-028)
                run.outcomes, self.people, bundle_word=bundle_word(run.scenario)
            ),
        }
        path = Path(self.settings.runs_dir) / run.run_id / "run.json"
        path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
