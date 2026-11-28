"""`flagtown` command-line interface (B17).

Today: `serve`, `version`, `doctor [--env | --offline]` and `provision --env`. Later phases add
`personas`, `run`, `replay`, `stats`, `results`, `mayor` and `export-sample`.
"""

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from flagtown import __version__, git_sha
from flagtown.config import FLAGSMITH_ENVS, Settings, load_settings
from flagtown.core.errors import ConfigError, FlagTownError
from flagtown.mayor.memo import plain_name

PACKAGE_DIR = Path(__file__).resolve().parent

app = typer.Typer(
    name="flagtown",
    help="FlagTown: AI citizens pre-flight your A/B tests through Flagsmith Experimentation.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def _load_or_exit() -> Settings:
    try:
        return load_settings()
    except ConfigError as exc:
        console.print(f"[bold red]Config error[/]\n{exc}")
        raise typer.Exit(1) from None


def _run_id(ref: str) -> str:
    """A run id from what a person types: the id, "3", "run 3", "test run 2" or "latest"."""
    from flagtown.sim.names import ALL_RUNS, resolve_run
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    rows = Repo(make_engine(_load_or_exit().database_url)).list_runs(limit=ALL_RUNS)
    found = resolve_run(ref, rows)
    if found is not None:
        return found
    if ref.startswith("run_"):
        return ref  # a recording that isn't in the database yet (replay reads files)
    console.print(f"[bold red]No run called {ref!r}.[/] List them with: uv run flagtown runs")
    raise typer.Exit(1)


def _run_name(run_id: str, settings: Settings) -> str:
    from flagtown.sim.names import ALL_RUNS, run_names
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    return run_names(Repo(make_engine(settings.database_url)).list_runs(limit=ALL_RUNS)).get(
        run_id, run_id
    )


def _check_env(env: str | None) -> None:
    if env is not None and env not in FLAGSMITH_ENVS:
        raise typer.BadParameter(
            f"unknown environment {env!r}; choose one of {', '.join(FLAGSMITH_ENVS)}",
            param_hint="--env",
        )


@app.command("version")
def version_cmd() -> None:
    """Print the FlagTown version and git commit."""
    console.print(f"flagtown {__version__} (git {git_sha()})")


@app.command()
def serve(
    reload: Annotated[bool, typer.Option(help="Restart when backend code changes.")] = False,
) -> None:
    """Run the API server on API_HOST:API_PORT (what `make dev` calls)."""
    import uvicorn

    from flagtown.doctor import listener_on
    from flagtown.logging import configure_logging

    settings = _load_or_exit()
    configure_logging(settings)
    if listener_on(settings.api_port):
        console.print(
            f"[bold red]Port {settings.api_port} is already in use[/] by another program. "
            "Two servers on one port would quietly split the traffic, so FlagTown won't start.\n"
            "Stop the other program, or set a different API_PORT in .env."
        )
        raise typer.Exit(1)
    uvicorn.run(
        "flagtown.main:create_app",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        reload=reload,
        reload_dirs=[str(PACKAGE_DIR)] if reload else None,
        log_config=None,
        lifespan="on",
        timeout_graceful_shutdown=10,
    )


@app.command()
def doctor(
    env: Annotated[
        str | None,
        typer.Option("--env", help="Live checks for: development, production or calibration."),
    ] = None,
    offline: Annotated[
        bool, typer.Option("--offline", help="Only local checks: config, keys, tools.")
    ] = False,
) -> None:
    """Check config, keys, tools and (with --env) the live Flagsmith setup. Exits 1 on any ❌."""
    from flagtown import doctor as checks

    _check_env(env)
    rows = [checks.python_row()]
    try:
        settings = load_settings()
    except ConfigError as exc:
        rows.append(checks.Row("config", "fail", str(exc)))
    else:
        rows.append(checks.Row("config", "ok", f"loaded ({settings.app_env})"))
        if env and not offline:
            with console.status(f"Checking Flagsmith {env}…"):
                rows += checks.live_rows(settings, env)  # type: ignore[arg-type]
        else:
            rows += checks.offline_rows(settings)

    mode = env if env and not offline else "offline"
    table = Table(title=f"FlagTown doctor · {mode}")
    table.add_column("Check", style="bold")
    table.add_column("", justify="center")
    table.add_column("Detail", overflow="fold")
    for row in rows:
        table.add_row(row.check, checks.ICONS[row.status], row.detail)
    console.print(table)
    failures = [row for row in rows if row.status == "fail"]
    if failures:
        console.print(f"[bold red]{len(failures)} check(s) failed.[/]")
        raise typer.Exit(1)
    console.print("[bold green]All checks passed.[/]")


@app.command()
def provision(
    env: Annotated[str, typer.Option("--env", help="development, production or calibration.")],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Print the exact Flagsmith CLI commands; change nothing."),
    ] = False,
    confirm_environment: Annotated[
        str | None,
        typer.Option("--confirm-environment", help="Required for production: type `production`."),
    ] = None,
    scenario: Annotated[
        str | None, typer.Option(help="A scenario pack (default: SCENARIO in .env).")
    ] = None,
) -> None:
    """Create what's missing in Flagsmith (flags, segments, override, metric, experiment) via the CLI."""
    from flagtown.flags.provision import provision as run_provision
    from flagtown.scenarios import get_scenario

    _check_env(env)
    if env == "production" and not dry_run and confirm_environment != "production":
        console.print(
            "[bold red]Production changes need the owner's typed approval in chat (A5)[/] "
            "and `--confirm-environment production`."
        )
        raise typer.Exit(2)
    settings = _load_or_exit()
    console.print(f"[bold]Flagsmith setup for {env}[/]{' (dry run)' if dry_run else ''}")
    try:
        pack = get_scenario(scenario or settings.scenario)
        steps = run_provision(
            settings,
            env,  # type: ignore[arg-type]
            dry_run=dry_run,
            echo=console.print,
            scenario=pack,
        )
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Stopped:[/] {exc}")
        raise typer.Exit(1) from None
    done = sum(step.ran for step in steps)
    console.print(
        f"[bold green]{done} command(s) ran[/]"
        if not dry_run
        else f"[bold]{len(steps)} command(s) would run[/]"
    )


def _run_table(run, last: str = "", *, blind: bool = False, name: str = "") -> Table:
    """The live table. `blind` (tuning runs, D-028) pools both menus: no per-variant results."""
    stats = run.stats()
    totals = stats["totals"]
    suffix = " · variant-blind" if blind else ""
    table = Table(
        title=f"{name or run.run_id} · {run.environment} · {run.mode} · {run.status}{suffix}"
    )
    table.add_column("Version")
    for column in ("Visitors", "Bought", "Rate", "Avg ₹", "Errors"):
        table.add_column(column, justify="right")
    blocks = stats["variants"].items()
    if blind:
        enrolled = sum(b["exposures"] for b in stats["variants"].values())
        converted = sum(b["conversions"] for b in stats["variants"].values())
        rate = converted / enrolled if enrolled else None
        blocks = [
            (
                "both (pooled)",
                {
                    "exposures": enrolled,
                    "conversions": converted,
                    "conversion_rate": rate,
                    "avg_cart_value_inr": None,
                    "errors": totals["errors"],
                },
            )
        ]
    for name, block in blocks:
        rate = f"{block['conversion_rate']:.0%}" if block["conversion_rate"] is not None else "—"
        avg = (
            f"{block['avg_cart_value_inr']:.0f}" if block["avg_cart_value_inr"] is not None else "—"
        )
        table.add_row(
            name if blind else plain_name(name),
            str(block["exposures"]),
            str(block["conversions"]),
            rate,
            avg,
            str(block["errors"]),
        )
    table.caption = (
        f"{totals['citizens']}/{run.population_size} citizens · "
        f"excluded {totals['excluded']} · local mirror" + (f"\n{last}" if last else "")
    )
    return table


def _print_realism(report: dict) -> None:
    """The variant-blind realism report (D-028): pooled across both menus."""
    rate = report["add_to_cart_rate"]
    leaves = ", ".join(f"{r['tag']} {r['count']}" for r in report["leave_reason_mix"]) or "none"
    contradictions = report["contradictions"]
    console.print(f"[bold]Realism ({report['label']})[/]")
    console.print(
        f"  add_to_cart rate {rate:.0%} · decided {report['decided']} · errors "
        f"{report['errors']} · excluded {report['excluded']}"
        if rate is not None
        else "  no enrolled citizens"
    )
    console.print(f"  leave reasons: {leaves}")
    console.print(
        f"  contradictions with own traits: {contradictions['citizens']} citizens (hunger "
        f"{contradictions['hunger']}, budget {contradictions['budget']})"
    )
    console.print(
        f"  over budget: {report['over_budget']['repairs']} repaired, "
        f"{report['over_budget']['errors']} still over (errors) · "
        + (
            f"'{report['bundle_word']} saves money' claims: {report['bundle_saves_money_claims']}"
            if report.get("bundle_word")
            else ""
        )
    )


@app.command()
def run(
    env: Annotated[
        str, typer.Option("--env", help="development, production or calibration.")
    ] = "development",
    size: Annotated[int, typer.Option("--size", help="How many citizens (1–400).")] = 20,
    mode: Annotated[
        str, typer.Option("--mode", help="mock (offline, Development only) or live.")
    ] = "mock",
    spawn_interval_ms: Annotated[
        int | None, typer.Option(help="Override SIM_SPAWN_INTERVAL_MS.")
    ] = None,
    scenario: Annotated[
        str | None, typer.Option(help="A scenario pack (default: SCENARIO in .env).")
    ] = None,
    blind: Annotated[
        bool | None,
        typer.Option(
            "--blind/--no-blind",
            help="Pool both menus in the output (default: on for live Development runs, which "
            "are tuning runs, D-028).",
        ),
    ] = None,
) -> None:
    """Run a simulation here, with a live table. The recording goes to runs/<run_id>/."""
    import asyncio

    from flagtown.flags.gateway import GatewayRegistry
    from flagtown.logging import configure_logging
    from flagtown.sim.runner import RunManager
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    _check_env(env)
    settings = _load_or_exit()
    configure_logging(settings, level="WARNING")
    is_blind = (mode == "live" and env == "development") if blind is None else blind

    async def main() -> None:
        registry = GatewayRegistry(settings)
        manager = RunManager(
            settings, repo=Repo(make_engine(settings.database_url)), gateways=registry
        )
        try:
            current = await manager.start(
                env, size, mode, spawn_interval_ms=spawn_interval_ms, scenario=scenario
            )
            await _watch_run(manager, current, settings, blind=is_blind)
        finally:
            await manager.shutdown()  # lets in-flight citizens finish, closes the LLM client
            await registry.close_all()

    try:
        asyncio.run(main())
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Stopped:[/] {exc}")
        raise typer.Exit(1) from None


async def _watch_run(manager, current, settings: Settings, *, blind: bool) -> None:
    """The live table until the run ends, then the realism report and what to do next."""
    from functools import partial

    from rich.live import Live

    from flagtown.sim.realism import bundle_word, realism_report

    queue, _ = current.channel.subscribe()
    table = partial(_run_table, blind=blind, name=_run_name(current.run_id, settings))
    with Live(table(current), console=console, refresh_per_second=4) as live:
        last = ""
        while (event := await queue.get()) is not None:
            if event["type"] == "citizen.decided":
                d = event["data"]
                did = "bought" if d["decision"] == "add_to_cart" else "left"
                last = f"{event['citizen_id']} {did}: {d['final_thought']}"
            live.update(table(current, last))
    await manager.wait(current.run_id)
    _print_realism(
        realism_report(current.outcomes, manager.people, bundle_word=bundle_word(current.scenario))
    )
    name = _run_name(current.run_id, settings)
    ref = name.split()[-1]
    nxt = (
        f"uv run flagtown resume {ref}   (it retries the citizens the pause cut off)"
        if current.status == "paused"
        else f"uv run flagtown mayor brief {ref}"
    )
    console.print(
        f"\n{name} ({current.run_id}) · status {current.status} · recording "
        f"runs/{current.run_id}/events.jsonl\nNext: {nxt}"
    )


@app.command("resume")
def resume_cmd(
    run_id: Annotated[str, typer.Argument(help='A paused run: "6", "run 6" or its id.')],
    blind: Annotated[
        bool | None,
        typer.Option(
            "--blind/--no-blind",
            help="Pool both menus in the output (default: on for Production and live "
            "Development runs).",
        ),
    ] = None,
) -> None:
    """Continue a paused run under the same id, model and prompt (D-017, D-038).

    It retries only the citizens a pause cut off (token budget or provider limits), and refuses
    if the model, the prompt or its wording changed since the run started (A6).
    """
    import asyncio

    from flagtown.flags.gateway import GatewayRegistry
    from flagtown.logging import configure_logging
    from flagtown.sim.runner import RunManager
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    run_id = _run_id(run_id)
    settings = _load_or_exit()
    configure_logging(settings, level="WARNING")
    repo = Repo(make_engine(settings.database_url))
    row = repo.get_run(run_id)
    if row is None:
        console.print(f"[red]No run {run_id}.[/]")
        raise typer.Exit(1)
    is_blind = (
        (
            row.environment == "production"
            or (row.mode == "live" and row.environment == "development")
        )
        if blind is None
        else blind
    )

    async def main() -> None:
        registry = GatewayRegistry(settings)
        manager = RunManager(settings, repo=repo, gateways=registry)
        try:
            current = await manager.resume(run_id)
            await _watch_run(manager, current, settings, blind=is_blind)
        finally:
            await manager.shutdown()
            await registry.close_all()

    try:
        asyncio.run(main())
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Not resumed:[/] {exc}")
        raise typer.Exit(1) from None


@app.command("runs")
def runs_cmd(
    tests: Annotated[bool, typer.Option("--tests", help="Also list test (mock) runs.")] = False,
    ids: Annotated[bool, typer.Option("--ids", help="Also show each run's id.")] = False,
) -> None:
    """List runs by name (Run 1, Run 2, …). Any command takes the name, the number or the id."""
    from datetime import datetime

    from flagtown.sim.names import ALL_RUNS, run_names
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    settings = _load_or_exit()
    rows = Repo(make_engine(settings.database_url)).list_runs(limit=ALL_RUNS)
    names = run_names(rows)
    table = Table(title="Runs (newest first)")
    for column in ("Name", "Where", "Citizens", "Bought", "Status", "Started") + (
        ("Id",) if ids else ()
    ):
        table.add_column(column)
    shown = 0
    for row in rows:
        if row.mode == "mock" and not tests:
            continue
        totals = json.loads(row.totals_json or "{}")
        started = (
            datetime.fromisoformat(row.started_at.replace("Z", "+00:00")).astimezone()
            if row.started_at
            else None
        )
        table.add_row(
            names[row.run_id],
            row.environment.capitalize() + (" (test)" if row.mode == "mock" else ""),
            str(row.population_size),
            str(totals.get("conversions", "—")),
            row.status,
            started.strftime("%d %b %H:%M") if started else "—",
            *((row.run_id,) if ids else ()),
        )
        shown += 1
    if shown == 0:
        console.print(
            "No runs yet. Start one with: uv run flagtown run --env development --size 20"
        )
        return
    console.print(table)
    console.print("Use a name or number anywhere, e.g. [bold]uv run flagtown mayor brief 3[/]")


@app.command("decisions")
def decisions_cmd(
    run_id: Annotated[str, typer.Argument()],
    limit: Annotated[int, typer.Option(help="How many (the first decided citizens by id).")] = 10,
    blind: Annotated[
        bool, typer.Option("--blind/--no-blind", help="Hide which menu each citizen saw.")
    ] = True,
    out: Annotated[Path | None, typer.Option(help="Also write the Markdown to this file.")] = None,
) -> None:
    """Show a run's decisions and its variant-blind realism report (no hand-picking)."""
    run_id = _run_id(run_id)
    from rich.markdown import Markdown

    from flagtown.personas.generator import load_personas
    from flagtown.scenarios import available, get_scenario
    from flagtown.sim.realism import (
        bundle_word,
        decisions_markdown,
        realism_markdown,
        realism_report,
    )
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    settings = _load_or_exit()
    repo = Repo(make_engine(settings.database_url))
    row = repo.get_run(run_id)
    if row is None:
        console.print(f"[red]No run {run_id}.[/]")
        raise typer.Exit(1)
    people = load_personas()
    outcomes = repo.outcomes(run_id)
    pack = get_scenario(row.scenario) if row.scenario in available() else get_scenario()
    word = bundle_word(pack)
    text = "\n".join(
        [
            f"# {run_id} · {row.environment} · {row.mode} · model `{row.model}` · "
            f"prompt `{row.prompt_version}`",
            "",
            *realism_markdown(realism_report(outcomes, people, bundle_word=word)),
            "",
            *decisions_markdown(outcomes, people, limit=limit, blind=blind, bundle_word=word),
        ]
    )
    if out is not None:
        out.write_text(text + "\n", encoding="utf-8")
    console.print(Markdown(text))


@app.command()
def replay(
    run_id: Annotated[str, typer.Argument(help='A run: "3", "run 3", "latest" or its id.')],
    speed: Annotated[float, typer.Option(help="0.25–8× the original pace.")] = 1.0,
) -> None:
    """Re-stream a recorded run in the terminal. Never calls Flagsmith or the LLM."""
    run_id = _run_id(run_id)
    import asyncio

    from flagtown.sim.replay import find_recording, replay_events

    settings = _load_or_exit()
    path = find_recording(Path(settings.runs_dir), run_id)  # runs/, then samples/
    if not path.exists():
        console.print(f"[red]No recording at {path}[/]")
        raise typer.Exit(1)

    async def main() -> None:
        async for event in replay_events(path, speed):
            data = event["data"]
            detail = data.get("final_thought") or data.get("variant") or data.get("reason") or ""
            console.print(
                f"{event['seq']:>5}  {event['type']:<18} {event['citizen_id'] or '':<6} {detail}"
            )

    try:
        asyncio.run(main())
    except ValueError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(2) from None


@app.command("export-sample")
def export_sample_cmd(
    run_id: Annotated[
        str, typer.Argument(help='A finished run: "3", "run 3", "latest" or its id.')
    ],
    to: Annotated[Path, typer.Option("--to", help="Where to write the sample.")] = Path(
        "samples/demo-run"
    ),
    force: Annotated[bool, typer.Option(help="Replace an existing sample.")] = False,
) -> None:
    """Copy a finished recording into samples/ (checked first) so it can be committed."""
    run_id = _run_id(run_id)
    from flagtown.sim.export import export_sample

    settings = _load_or_exit()
    try:
        result = export_sample(Path(settings.runs_dir) / run_id, to, force=force)
    except FlagTownError as exc:
        console.print(f"[bold red]Not exported:[/] {exc}")
        raise typer.Exit(1) from None
    console.print(
        f"Exported {result.run_id}: {result.events} events → {result.dest}/ "
        "(events.jsonl, run.json, README.md)"
    )


world_app = typer.Typer(help="World flags: the festival banner (B12).", no_args_is_help=True)
app.add_typer(world_app, name="world")


@world_app.command("show")
def world_show(
    env: Annotated[str, typer.Option("--env", help="development, production or calibration.")] = (
        "development"
    ),
) -> None:
    """Read the environment's festival banner and default menu language once."""
    import asyncio

    from flagtown.flags.gateway import GatewayRegistry
    from flagtown.flags.world import state_from

    _check_env(env)
    settings = _load_or_exit()

    async def main() -> None:
        registry = GatewayRegistry(settings)
        try:
            flags = await registry.get(env).get_environment_flags()  # type: ignore[arg-type]
            console.print_json(data=state_from(env, flags).to_json())
        finally:
            await registry.close_all()

    try:
        asyncio.run(main())
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Stopped:[/] {exc}")
        raise typer.Exit(1) from None


@world_app.command("watch")
def world_watch(
    env: Annotated[str, typer.Option("--env", help="development, production or calibration.")] = (
        "development"
    ),
    interval: Annotated[
        float | None, typer.Option(help="Seconds between polls (default WORLD_POLL_INTERVAL_S).")
    ] = None,
) -> None:
    """Poll the banner and print each `world.flags_changed` event until Ctrl-C.

    It's the same poller a run uses. Toggle stall_festival_banner in the Flagsmith dashboard
    while this runs, and the event appears within a poll interval. It spends no LLM tokens.
    """
    import asyncio
    import json as json_module

    from flagtown.core.clock import iso_now
    from flagtown.flags.gateway import GatewayRegistry
    from flagtown.flags.world import WorldPoller

    _check_env(env)
    settings = _load_or_exit()
    seq = 0

    def printed(old, new) -> None:
        nonlocal seq
        seq += 1
        event = {
            "seq": seq,
            "type": "world.flags_changed",
            "run_id": None,
            "ts": iso_now(),
            "citizen_id": None,
            "data": {"festival_banner": new.banner_json()},
        }
        console.print(json_module.dumps(event, ensure_ascii=False))

    async def main() -> None:
        registry = GatewayRegistry(settings)
        poller = WorldPoller(
            env,
            registry.get(env),  # type: ignore[arg-type]
            interval or settings.world_poll_interval_s,
            on_change=printed,
        )
        try:
            state = await poller.poll_once()
            console.print(
                f"Watching {env} every {poller.interval_s:g} s (Ctrl-C to stop). Now: "
                f"banner {'ON' if state.festival_banner.enabled else 'off'} "
                f"({state.festival_banner.text!r}), menu language {state.menu_language_default}."
            )
            poller.start()
            await asyncio.Event().wait()
        finally:
            await poller.stop()
            await registry.close_all()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("Stopped watching.")
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Stopped:[/] {exc}")
        raise typer.Exit(1) from None


@app.command("import-sample")
def import_sample_cmd(
    source: Annotated[Path, typer.Option("--from", help="A sample folder.")] = Path(
        "samples/demo-run"
    ),
) -> None:
    """Load a committed sample run into the database, so it can be briefed (no tokens spent)."""
    import json as json_module

    from flagtown.personas.generator import load_personas
    from flagtown.scenarios import get_scenario
    from flagtown.sim.export import import_sample
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    settings = _load_or_exit()
    repo = Repo(make_engine(settings.database_url))
    try:
        meta = json_module.loads((source / "run.json").read_text(encoding="utf-8"))
        pack = get_scenario(meta.get("scenario") or settings.scenario)
        run_id, imported = import_sample(
            source, repo, Path(settings.runs_dir), load_personas(), pack
        )
    except FlagTownError as exc:
        console.print(f"[bold red]Not imported:[/] {exc}")
        raise typer.Exit(1) from None
    state = "imported" if imported else "already in the database"
    console.print(f"{run_id}: {state}. Next: uv run flagtown mayor brief {run_id}")


# ---------------------------------------------------------------------- the Mayor (B15)

mayor_app = typer.Typer(
    help="The Mayor: memo, proposals, human approval (B15).", no_args_is_help=True
)
app.add_typer(mayor_app, name="mayor")
results_app = typer.Typer(
    help="The official Flagsmith result of a run (B15.1).", no_args_is_help=True
)
app.add_typer(results_app, name="results")
REFUSED_EXIT = 3


def _mayor_service(settings: Settings):
    from flagtown.mayor.service import MayorService
    from flagtown.sim.runner import RunManager
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    repo = Repo(make_engine(settings.database_url))
    runs = RunManager(settings, repo=repo)
    return MayorService(settings, repo, runs, runs.llm)


def _proposals_table(rows) -> Table:
    from flagtown.mayor.service import proposal_json

    table = Table(title="Proposals (nothing runs until a human approves it)", show_lines=True)
    for column in ("id", "kind", "env", "risk", "status", "title / commands"):
        table.add_column(column)
    for row in rows:
        p = proposal_json(row)
        commands = "\n".join(f"$ {c}" for c in p["commands"])
        table.add_row(
            p["id"],
            p["kind"],
            p["environment"],
            p["risk"],
            p["status"],
            f"{p['title']}\n{commands}",
        )
    return table


@mayor_app.command("brief")
def mayor_brief(
    run_id: Annotated[
        str, typer.Argument(help='A finished run: "3", "run 3", "latest" or its id.')
    ],
    no_llm: Annotated[bool, typer.Option("--no-llm", help="Template narrative only.")] = False,
) -> None:
    """Write the Mayor's memo and proposals for a finished run."""
    run_id = _run_id(run_id)
    import asyncio

    from rich.markdown import Markdown

    settings = _load_or_exit()
    mayor = _mayor_service(settings)

    async def main():
        try:
            return await mayor.brief(run_id, use_llm=not no_llm, actor="cli")
        finally:
            await mayor.runs.llm.aclose()

    try:
        result = asyncio.run(main())
    except FlagTownError as exc:
        console.print(f"[bold red]No brief:[/] {exc}")
        raise typer.Exit(1) from None
    console.print(Markdown(result.memo.markdown))
    console.print(_proposals_table(result.proposals))
    console.print(f"memo {result.memo.memo_id} · narrative: {result.memo.source}")


@mayor_app.command("memo")
def mayor_memo(memo_id: Annotated[str, typer.Argument()]) -> None:
    """Print a stored memo."""
    from rich.markdown import Markdown

    mayor = _mayor_service(_load_or_exit())
    try:
        console.print(Markdown(mayor.memo(memo_id).markdown))
    except FlagTownError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from None


@mayor_app.command("list")
def mayor_list(
    status: Annotated[
        str | None, typer.Option(help="pending, approved, rejected, executed, failed")
    ] = None,
) -> None:
    """List proposals, newest first."""
    mayor = _mayor_service(_load_or_exit())
    console.print(_proposals_table(mayor.repo.list_proposals(status=status)))


@mayor_app.command("approve")
def mayor_approve(
    proposal_id: Annotated[str, typer.Argument()],
    by: Annotated[str, typer.Option("--by", help="Your name, for the audit log.")],
    confirm_environment: Annotated[
        str | None, typer.Option(help="Skip the prompt: the environment name, typed.")
    ] = None,
    experiment_ended: Annotated[
        bool, typer.Option(help="set_winner_value only: the experiment has ended (MT-14).")
    ] = False,
) -> None:
    """Approve a proposal. You have to type its environment name (B15.4)."""
    from flagtown.mayor.proposals import ConfirmationRequired, ExperimentNotEnded
    from flagtown.mayor.service import proposal_json

    mayor = _mayor_service(_load_or_exit())
    try:
        row = mayor.proposal(proposal_id)
    except FlagTownError as exc:
        console.print(f"[red]{exc}[/]")
        raise typer.Exit(1) from None
    p = proposal_json(row)
    console.print(f"[bold]{p['title']}[/] ({p['kind']}, {p['environment']}, risk {p['risk']})")
    for command in p["commands"]:
        console.print(f"  $ {command}", markup=False)
    from flagtown.mayor.proposals import needs_production_confirmation

    expected = (
        "production"
        if needs_production_confirmation(row.kind, row.environment)
        else row.environment
    )
    if expected == "production" and row.environment != "production":
        console.print("This creates a project-wide flag: it will exist (off) in Production too.")
    typed = confirm_environment
    if typed is None:
        typed = typer.prompt(
            f"Type the environment name to approve ({expected})",
            default="",
            show_default=False,
        )
    ended = experiment_ended
    if row.kind == "set_winner_value" and not ended:
        answer = typer.prompt(
            "Has the experiment ended in the Flagsmith dashboard (MT-14)? Type 'ended' to confirm",
            default="",
            show_default=False,
        )
        ended = answer.strip().lower() == "ended"
    try:
        updated = mayor.approve(
            proposal_id, approver=by, confirm_environment=typed, experiment_ended=ended
        )
    except (ConfirmationRequired, ExperimentNotEnded) as exc:
        console.print(f"[bold red]Refused:[/] {exc}")
        raise typer.Exit(REFUSED_EXIT) from None
    except FlagTownError as exc:
        console.print(f"[bold red]Not approved:[/] {exc}")
        raise typer.Exit(1) from None
    console.print(
        f"{updated.id} approved by {updated.decided_by}. Run it: flagtown mayor execute {updated.id}"
    )


@mayor_app.command("tidy")
def mayor_tidy() -> None:
    """Close open copies of the same suggestion (keeps the approved or newest one, audited)."""
    mayor = _mayor_service(_load_or_exit())
    closed = mayor.tidy("cli")
    if closed:
        console.print(f"Closed {len(closed)} copies as replaced: {', '.join(closed)}")
    else:
        console.print("No copies: every open suggestion is a different change.")


@mayor_app.command("reject")
def mayor_reject(
    proposal_id: Annotated[str, typer.Argument()],
    by: Annotated[str, typer.Option("--by")],
    reason: Annotated[str | None, typer.Option()] = None,
) -> None:
    """Reject a pending proposal."""
    mayor = _mayor_service(_load_or_exit())
    try:
        updated = mayor.reject(proposal_id, approver=by, reason=reason)
    except FlagTownError as exc:
        console.print(f"[bold red]Not rejected:[/] {exc}")
        raise typer.Exit(1) from None
    console.print(f"{updated.id} rejected by {updated.decided_by}.")


@mayor_app.command("execute")
def mayor_execute(
    proposal_id: Annotated[str, typer.Argument()],
    by: Annotated[str, typer.Option("--by")] = "cli",
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the exact commands only.")
    ] = False,
) -> None:
    """Run an approved proposal (CLI first, verified Admin API fallback). Every attempt is audited."""
    mayor = _mayor_service(_load_or_exit())
    try:
        report = mayor.execute(proposal_id, actor=by, dry_run=dry_run)
    except FlagTownError as exc:
        console.print(f"[bold red]Not run:[/] {exc}")
        raise typer.Exit(1) from None
    for attempt in report.attempts:
        mark = {"ok": "✅", "error": "❌", "dry_run": "👀"}[attempt.outcome]
        console.print(f"{mark} [{attempt.via}] {attempt.command}", markup=False)
        if attempt.detail and attempt.outcome != "dry_run":
            console.print(f"   {attempt.detail[:300]}", markup=False)
    label = "dry run: nothing was changed" if dry_run else report.status
    console.print(f"{proposal_id}: {label}")
    if report.status == "failed":
        raise typer.Exit(1)


@results_app.command("record")
def results_record(
    run_id: Annotated[str, typer.Argument()],
    from_json: Annotated[
        Path | None, typer.Option("--from-json", help="A JSON file instead of the prompts.")
    ] = None,
) -> None:
    """Type in the official numbers from the Flagsmith dashboard's Results panel."""
    run_id = _run_id(run_id)
    import json as json_module

    from pydantic import ValidationError

    from flagtown.mayor.results import FlagsmithResultIn, record_result

    settings = _load_or_exit()
    mayor = _mayor_service(settings)
    if mayor.repo.get_run(run_id) is None:
        console.print(f"[red]No run {run_id}.[/]")
        raise typer.Exit(1)
    if from_json is not None:
        payload = json_module.loads(from_json.read_text(encoding="utf-8"))
    else:
        console.print(
            "Copy the numbers from the experiment's Results panel. Leave optional ones blank."
        )
        variants = {}
        pack = mayor.runs.scenario_for(run_id)
        for name in pack.variants:
            exposures = typer.prompt(f"{name}: exposures (identities)", type=int)
            conversions = typer.prompt(f"{name}: conversions", type=int)
            low = typer.prompt(
                f"{name}: credible interval low % (optional)", default="", show_default=False
            )
            high = typer.prompt(
                f"{name}: credible interval high % (optional)", default="", show_default=False
            )
            block = {"exposures": exposures, "conversions": conversions}
            if low and high:
                block["credible_interval"] = [float(low) / 100, float(high) / 100]
            variants[name] = block
        win = typer.prompt(
            f"{pack.treatment}: probability of being best % (optional)",
            default="",
            show_default=False,
        )
        payload = {
            "variants": variants,
            "win_probability": {pack.treatment: float(win) / 100} if win else None,
            "entered_by": typer.prompt("Your name", default="", show_default=False) or None,
            "notes": typer.prompt("Notes (optional)", default="", show_default=False) or None,
        }
        experiment_id = typer.prompt("Experiment id (optional)", default="", show_default=False)
        if experiment_id:
            payload["experiment_id"] = int(experiment_id)
    try:
        body = FlagsmithResultIn.model_validate({"source": "entered_from_dashboard", **payload})
    except ValidationError as exc:
        console.print(f"[bold red]Not recorded:[/] {exc.errors()[0]['msg']}")
        raise typer.Exit(1) from None
    unknown = body.unknown_variants(mayor.runs.scenario_for(run_id))
    if unknown:
        console.print(f"[bold red]Not recorded:[/] unknown variants {unknown} for this run")
        raise typer.Exit(1)
    row = record_result(mayor.repo, run_id, body)
    console.print(f"Recorded result #{row.id} for {run_id} (source {row.source}).")


@results_app.command("fetch")
def results_fetch(run_id: Annotated[str, typer.Argument()]) -> None:
    """Read the official result from Flagsmith's experiment results API and record it."""
    run_id = _run_id(run_id)
    from flagtown.mayor.results import fetch_result, record_result

    settings = _load_or_exit()
    mayor = _mayor_service(settings)
    run = mayor.repo.get_run(run_id)
    if run is None:
        console.print(f"[red]No run {run_id}.[/]")
        raise typer.Exit(1)
    try:
        recorded = mayor.runs.recorded_meta(run_id).get("flagsmith_experiment") or {}
        body = fetch_result(
            settings,
            run.environment,
            mayor.runs.scenario_for(run_id),
            experiment_id=recorded.get("id"),
        )
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Not fetched:[/] {exc}")
        raise typer.Exit(1) from None
    row = record_result(mayor.repo, run_id, body)
    shown = ", ".join(f"{name}: {v.conversions}/{v.exposures}" for name, v in body.variants.items())
    console.print(f"Recorded result #{row.id} for {run_id} from Flagsmith ({shown}).")


@app.command("scenarios")
def scenarios_cmd() -> None:
    """List the scenario packs: any A/B test FlagTown can run is a folder (D-030)."""
    from flagtown.scenarios import available, get_scenario

    table = Table(title="Scenario packs (backend/flagtown/scenarios/)")
    for column in ("key", "experiment", "flag", "metric", "variants", "items"):
        table.add_column(column)
    for key in available():
        info = get_scenario(key).summary()
        table.add_row(
            key,
            info["experiment"],
            info["flag"],
            info["metric_event"],
            " vs ".join(info["variants"]),
            str(info["items"]),
        )
    console.print(table)


personas_app = typer.Typer(help="The 400 synthetic citizens (B9).", no_args_is_help=True)
app.add_typer(personas_app, name="personas")


@personas_app.command("generate")
def personas_generate(seed: Annotated[int, typer.Option(help="Random seed.")] = 42) -> None:
    """Write data/personas.v2.json deterministically (same seed → same bytes)."""
    import hashlib

    from flagtown.personas.generator import write_personas

    path = write_personas(seed=seed)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    console.print(f"Wrote {path.name} · 400 citizens · sha256 {digest[:16]}…")


@personas_app.command("show")
def personas_show(
    citizen_id: Annotated[
        str | None, typer.Argument(help="e.g. c0042; omit for a summary.")
    ] = None,
) -> None:
    """Show one citizen with its computed segments, or a summary of the population."""
    from collections import Counter

    from flagtown.personas.generator import load_personas
    from flagtown.sim.segments import segments_for

    people = load_personas()
    if citizen_id:
        person = next((p for p in people if p.citizen_id == citizen_id), None)
        if person is None:
            console.print(f"[red]No citizen {citizen_id}[/]")
            raise typer.Exit(1)
        table = Table(title=f"{person.citizen_id} · {person.name}")
        table.add_column("Trait")
        table.add_column("Value")
        for key, value in person.traits.model_dump().items():
            table.add_row(key, str(value))
        table.add_row(
            "segments", ", ".join(sorted(segments_for(person.traits.model_dump()))) or "none"
        )
        console.print(table)
        return
    table = Table(title=f"{len(people)} citizens")
    table.add_column("Trait")
    table.add_column("Distribution")
    for trait in (
        "occupation",
        "preferred_language",
        "network",
        "price_sensitivity",
        "tea_preference",
    ):
        counts = Counter(getattr(p.traits, trait) for p in people)
        table.add_row(trait, ", ".join(f"{k} {v}" for k, v in counts.most_common()))
    segs = Counter(s for p in people for s in segments_for(p.traits.model_dump()))
    table.add_row("segments", ", ".join(f"{k} {v}" for k, v in segs.most_common()))
    console.print(table)


if __name__ == "__main__":
    app()
