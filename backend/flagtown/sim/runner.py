"""RunManager: starts, streams, stops and records simulation runs (B12).

- One active run per environment at a time.
- Citizens are spawned every SIM_SPAWN_INTERVAL_MS, each as its own task.
- `stats.updated` goes out about every 2 s.
- Stop: no more spawning, the citizens already in flight finish, then the run ends `stopped`
  with no task left behind.
- End of run: wait for every citizen, flush Flagsmith events, then mark it
  `completed`/`stopped`/`failed`, write run.json and the DB row, and close the stream.
- Integrity (A6): a mock run is refused anywhere except Development, before anything is created.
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
from flagtown.agents.citizen import Decider
from flagtown.agents.mock import MockDecider
from flagtown.config import FLAGSMITH_ENVS, Settings
from flagtown.core.clock import iso_now
from flagtown.core.errors import FlagTownError, IntegrityError
from flagtown.core.events import EventBus, RunChannel
from flagtown.core.ids import new_run_id
from flagtown.core.redact import mask_secrets
from flagtown.core.scenario import Scenario
from flagtown.flags.fake_gateway import FakeGateway
from flagtown.flags.gateway import FlagsmithGateway, GatewayRegistry
from flagtown.personas.generator import DEFAULT_PATH, load_personas
from flagtown.personas.schema import Persona
from flagtown.sim.engine import RunContext, visit
from flagtown.sim.stats import Outcome, compute_stats
from flagtown.stall.scenario import KULHAD_CORNER
from flagtown.store.models import RunRow
from flagtown.store.repo import Repo

log = structlog.get_logger("flagtown.runs")

DeciderFactory = Callable[[str, str, Settings], Decider]


class RunConflict(FlagTownError):
    code = "run_conflict"
    status_code = 409


class RunNotFound(FlagTownError):
    code = "run_not_found"
    status_code = 404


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
    outcomes: list[Outcome] = field(default_factory=list)
    inflight: set[asyncio.Task[None]] = field(default_factory=set)
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task[None] | None = None

    def stats(self, segment: str | None = None) -> dict[str, Any]:
        return compute_stats(self.outcomes, segment=segment, variants=self.scenario.variants)

    def info(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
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
        scenario: Scenario = KULHAD_CORNER,
        stats_interval_s: float = 2.0,
        mock_latency: tuple[float, float] = (0.05, 0.25),
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.bus = bus or EventBus()
        self.gateways = gateways or GatewayRegistry(settings)
        self.scenario = scenario
        self.stats_interval_s = stats_interval_s
        self.mock_latency = mock_latency
        self._people = personas
        self._decider_factory = decider_factory or self._default_decider
        self._mock_gateway = mock_gateway_factory or (
            lambda env: FakeGateway(env, experiment_flag=settings.flagsmith_experiment_flag)
        )
        self._active: dict[str, Run] = {}
        self._runs: dict[str, Run] = {}

    # ------------------------------------------------------------------ lookup

    @property
    def people(self) -> list[Persona]:
        if self._people is None:
            self._people = load_personas()
        return self._people

    def recording_path(self, run_id: str) -> Path:
        return Path(self.settings.runs_dir) / run_id / "events.jsonl"

    def get(self, run_id: str) -> Run | None:
        return self._runs.get(run_id)

    def active(self) -> list[Run]:
        return list(self._active.values())

    # ------------------------------------------------------------------ control

    def _default_decider(self, mode: str, environment: str, settings: Settings) -> Decider:
        if mode == "mock":
            return MockDecider(environment, latency=self.mock_latency)
        raise FlagTownError(
            "Live runs need the LLM citizen, which arrives in Phase 4.",
            code="not_implemented",
            status_code=501,
        )

    async def start(
        self,
        environment: str,
        population_size: int,
        mode: str,
        *,
        spawn_interval_ms: int | None = None,
    ) -> Run:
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
        if not 1 <= population_size <= len(self.people):
            raise FlagTownError(
                f"population_size must be 1–{len(self.people)}", code="bad_request", status_code=400
            )
        if environment in self._active:
            raise RunConflict(
                f"A run is already active in {environment}: "
                f"{self._active[environment].run_id}. Stop it first."
            )
        decider = self._decider_factory(mode, environment, self.settings)
        gateway = (
            self._mock_gateway(environment) if mode == "mock" else self.gateways.get(environment)
        )

        run_id = new_run_id(environment)
        folder = Path(self.settings.runs_dir) / run_id
        folder.mkdir(parents=True, exist_ok=True)
        channel = self.bus.open(run_id, folder / "events.jsonl")
        run = Run(
            run_id=run_id,
            environment=environment,
            mode=mode,
            population_size=population_size,
            spawn_interval_ms=self.settings.sim_spawn_interval_ms
            if spawn_interval_ms is None
            else spawn_interval_ms,
            people=self.people[:population_size],
            channel=channel,
            gateway=gateway,
            decider=decider,
            scenario=self.scenario,
        )
        channel.stats_provider = run.stats
        channel.state = run.info()
        self.repo.create_run(
            RunRow(
                run_id=run_id,
                environment=environment,
                mode=mode,
                scenario=self.scenario.key,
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
        self._write_run_json(run)
        self._active[environment] = run
        self._runs[run_id] = run
        run.task = asyncio.create_task(self._execute(run), name=f"run:{run_id}")
        log.info(
            "run.start",
            run_id=run_id,
            environment=environment,
            mode=mode,
            population=population_size,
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

    # ------------------------------------------------------------------ execution

    async def _visit_and_store(self, run: Run, ctx: RunContext, persona: Persona) -> None:
        outcome = await visit(ctx, persona)
        run.outcomes.append(outcome)
        try:
            self.repo.add_outcome(run.run_id, outcome)
        except Exception:
            log.exception("run.persist_failed", run_id=run.run_id, citizen_id=persona.citizen_id)

    async def _stats_loop(self, run: Run) -> None:
        while True:
            await asyncio.sleep(self.stats_interval_s)
            run.channel.emit("stats.updated", run.stats())

    async def _execute(self, run: Run) -> None:
        channel = run.channel
        run.started_at = iso_now()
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
            },
        )
        ctx = RunContext(
            run.run_id,
            run.environment,
            channel,
            run.gateway,
            run.decider,
            run.scenario,
            self.settings.flagsmith_metric_event,
        )
        stats_task = asyncio.create_task(self._stats_loop(run), name=f"stats:{run.run_id}")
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
            run.ended_at = iso_now()
            stats = run.stats()
            channel.emit("stats.updated", stats)
            if run.status == "failed":
                channel.emit("run.failed", {"message": run.error})
            else:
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
                "metric_event": self.settings.flagsmith_metric_event,
                "experiment_flag": self.settings.flagsmith_experiment_flag,
            },
            "temperature": run.decider.temperature,
            "prompt_sha256": run.decider.prompt_sha256,
            "persona_file": DEFAULT_PATH.name,
            "persona_sha256": persona_file_sha256(),
            "git_sha": git_sha(),
            "error": run.error,
            "totals": totals or {},
        }
        path = Path(self.settings.runs_dir) / run.run_id / "run.json"
        path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
