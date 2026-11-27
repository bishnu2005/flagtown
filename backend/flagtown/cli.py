"""`flagtown` command-line interface (B17).

Today: `serve`, `version`, `doctor [--env | --offline]` and `provision --env`. Later phases add
`personas`, `run`, `replay`, `stats`, `results`, `mayor` and `export-sample`.
"""

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from flagtown import __version__, git_sha
from flagtown.config import FLAGSMITH_ENVS, Settings, load_settings
from flagtown.core.errors import ConfigError, FlagTownError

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
) -> None:
    """Create what's missing in Flagsmith (flags, segments, override, metric, experiment) via the CLI."""
    from flagtown.flags.provision import provision as run_provision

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
        steps = run_provision(settings, env, dry_run=dry_run, echo=console.print)  # type: ignore[arg-type]
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Stopped:[/] {exc}")
        raise typer.Exit(1) from None
    done = sum(step.ran for step in steps)
    console.print(
        f"[bold green]{done} command(s) ran[/]"
        if not dry_run
        else f"[bold]{len(steps)} command(s) would run[/]"
    )


def _run_table(run, last: str = "") -> Table:
    stats = run.stats()
    totals = stats["totals"]
    table = Table(title=f"{run.run_id} · {run.environment} · {run.mode} · {run.status}")
    table.add_column("Variant")
    for column in ("Exposures", "Conversions", "Rate", "Avg ₹", "Errors"):
        table.add_column(column, justify="right")
    for name, block in stats["variants"].items():
        rate = f"{block['conversion_rate']:.0%}" if block["conversion_rate"] is not None else "—"
        avg = (
            f"{block['avg_cart_value_inr']:.0f}" if block["avg_cart_value_inr"] is not None else "—"
        )
        table.add_row(
            name,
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
) -> None:
    """Run a simulation here, with a live table. The recording goes to runs/<run_id>/."""
    import asyncio

    from rich.live import Live

    from flagtown.flags.gateway import GatewayRegistry
    from flagtown.logging import configure_logging
    from flagtown.sim.runner import RunManager
    from flagtown.store.db import make_engine
    from flagtown.store.repo import Repo

    _check_env(env)
    settings = _load_or_exit()
    configure_logging(settings, level="WARNING")

    async def main() -> None:
        registry = GatewayRegistry(settings)
        manager = RunManager(
            settings, repo=Repo(make_engine(settings.database_url)), gateways=registry
        )
        try:
            current = await manager.start(env, size, mode, spawn_interval_ms=spawn_interval_ms)
            queue, _ = current.channel.subscribe()
            with Live(_run_table(current), console=console, refresh_per_second=4) as live:
                last = ""
                while (event := await queue.get()) is not None:
                    if event["type"] == "citizen.decided":
                        d = event["data"]
                        last = f"{event['citizen_id']}: {d['decision']} — {d['final_thought']}"
                    live.update(_run_table(current, last))
            await manager.wait(current.run_id)
            console.print(
                f"\nRecording: runs/{current.run_id}/events.jsonl · status {current.status}"
            )
        finally:
            await manager.shutdown()  # lets in-flight citizens finish, closes the LLM client
            await registry.close_all()

    try:
        asyncio.run(main())
    except (FlagTownError, ConfigError) as exc:
        console.print(f"[bold red]Stopped:[/] {exc}")
        raise typer.Exit(1) from None


@app.command()
def replay(
    run_id: Annotated[str, typer.Argument(help="e.g. run_20261128-1200_dev_ab3k")],
    speed: Annotated[float, typer.Option(help="0.25–8× the original pace.")] = 1.0,
) -> None:
    """Re-stream a recorded run in the terminal. Never calls Flagsmith or the LLM."""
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
    run_id: Annotated[str, typer.Argument(help="A finished run in runs/.")],
    to: Annotated[Path, typer.Option("--to", help="Where to write the sample.")] = Path(
        "samples/demo-run"
    ),
    force: Annotated[bool, typer.Option(help="Replace an existing sample.")] = False,
) -> None:
    """Copy a finished recording into samples/ (checked first) so it can be committed."""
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


personas_app = typer.Typer(help="The 400 synthetic citizens (B9).", no_args_is_help=True)
app.add_typer(personas_app, name="personas")


@personas_app.command("generate")
def personas_generate(seed: Annotated[int, typer.Option(help="Random seed.")] = 42) -> None:
    """Write data/personas.v1.json deterministically (same seed → same bytes)."""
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
