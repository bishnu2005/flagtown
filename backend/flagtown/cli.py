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


if __name__ == "__main__":
    app()
