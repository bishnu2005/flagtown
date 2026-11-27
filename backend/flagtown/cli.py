"""`flagtown` command-line interface (B17).

Phase 0 ships `serve`, `version` and `doctor --offline`. Later phases add `personas`, `run`,
`replay`, `stats`, `results`, `mayor` and `export-sample`, plus live checks for `doctor --env`.
"""

import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.table import Table

from flagtown import __version__, git_sha
from flagtown.config import FLAGSMITH_ENVS, Settings, load_settings
from flagtown.core.errors import ConfigError
from flagtown.core.redact import mask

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


def _listener_on(port: int) -> bool:
    """True if something already accepts connections on localhost:port (IPv4 or IPv6)."""
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, port), timeout=0.3):
                return True
        except OSError:
            continue
    return False


def _is_flagtown(port: int) -> bool:
    try:
        body = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=1).json()
    except (httpx.HTTPError, ValueError):
        return False
    return isinstance(body, dict) and {"flagsmith", "llm", "git_sha"} <= set(body)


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

    from flagtown.logging import configure_logging

    settings = _load_or_exit()
    configure_logging(settings)
    if _listener_on(settings.api_port):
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


@dataclass
class _Row:
    check: str
    status: str  # ok | todo | warn | fail | info
    detail: str


_ICONS = {"ok": "✅", "todo": "⏳", "warn": "⚠️", "fail": "❌", "info": "ℹ️"}


def _tool_row(tool: str, *, required: bool, needed_for: str) -> _Row:
    path = shutil.which(tool)
    if path is None:
        status = "fail" if required else "warn"
        return _Row(f"tool: {tool}", status, f"not found on PATH (needed for {needed_for})")
    try:
        out = subprocess.run(
            [tool, "--version"], capture_output=True, text=True, timeout=10, check=False
        )
        first_line = (out.stdout or out.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        first_line = path
    return _Row(f"tool: {tool}", "ok", first_line)


def _key_row(name: str, value: str | None, task: str, *, shape: str | None = None) -> _Row:
    if not value:
        return _Row(name, "todo", f"not set yet ({task})")
    if shape and not value.startswith(shape):
        return _Row(name, "warn", f"set ({mask(value)}) but expected a key starting with {shape}")
    return _Row(name, "ok", f"set ({mask(value)})")


def _offline_rows(settings: Settings) -> list[_Row]:
    rows: list[_Row] = []
    for env in FLAGSMITH_ENVS:
        secret = settings.flagsmith_env_key(env)
        rows.append(
            _key_row(
                f"FLAGSMITH_ENV_KEY_{env.upper()}",
                secret.get_secret_value() if secret else None,
                "MT-04",
                shape="ser.",
            )
        )
    admin = settings.flagsmith_admin_api_key
    rows.append(
        _key_row("FLAGSMITH_ADMIN_API_KEY", admin.get_secret_value() if admin else None, "MT-05")
    )
    project = settings.flagsmith_project_id
    rows.append(
        _Row("FLAGSMITH_PROJECT_ID", "ok", str(project))
        if project is not None
        else _Row("FLAGSMITH_PROJECT_ID", "todo", "not set yet (MT-05)")
    )
    if settings.llm_provider in ("mock", "ollama"):
        rows.append(_Row("LLM_API_KEY", "ok", f"not needed for {settings.llm_provider}"))
    else:
        key = settings.llm_api_key
        rows.append(_key_row("LLM_API_KEY", key.get_secret_value() if key else None, "MT-11"))
    rows.append(
        _Row("LLM_MODEL", "ok", f"{settings.llm_provider} · {settings.llm_model}")
        if settings.llm_model
        else _Row("LLM_MODEL", "todo", f"not set yet for {settings.llm_provider} (MT-11)")
    )

    rows.append(_tool_row("git", required=True, needed_for="commits and gates"))
    rows.append(_tool_row("uv", required=True, needed_for="Python and dependencies"))
    rows.append(_tool_row("make", required=True, needed_for="make targets"))
    rows.append(_tool_row("flagsmith", required=False, needed_for="Phase 1 and the Mayor"))
    rows.append(_tool_row("websocat", required=False, needed_for="Phase 3 stream check"))
    rows.append(_tool_row("cloudflared", required=False, needed_for="Phase 8 tunnel"))

    ignored = subprocess.run(["git", "check-ignore", "-q", ".env"], capture_output=True).returncode
    if ignored == 0:
        rows.append(_Row(".env git-ignored", "ok", "yes"))
    elif ignored == 1:
        rows.append(_Row(".env git-ignored", "fail", "NO: secrets could be committed"))
    else:
        rows.append(_Row(".env git-ignored", "warn", "not inside a git repo"))

    port = settings.api_port
    if not _listener_on(port):
        rows.append(_Row(f"API port {port}", "ok", "free"))
    elif _is_flagtown(port):
        rows.append(_Row(f"API port {port}", "ok", "the FlagTown API is already running here"))
    else:
        rows.append(
            _Row(
                f"API port {port}",
                "fail",
                "used by another program: stop it, or set a different API_PORT",
            )
        )
    return rows


@app.command()
def doctor(
    env: Annotated[
        str | None,
        typer.Option("--env", help="Flagsmith environment for live checks (Phase 1)."),
    ] = None,
    offline: Annotated[
        bool, typer.Option("--offline", help="Only local checks: config, keys, tools.")
    ] = False,
) -> None:
    """Check config, keys and tools. Exits non-zero if anything is ❌."""
    rows = [
        _Row(
            "python",
            "ok" if sys.version_info[:2] == (3, 12) else "fail",
            sys.version.split()[0],
        )
    ]
    try:
        settings = load_settings()
    except ConfigError as exc:
        rows.append(_Row("config", "fail", str(exc)))
        settings = None
    else:
        rows.append(_Row("config", "ok", f"loaded ({settings.app_env})"))
        rows += _offline_rows(settings)
    if env and not offline:
        rows.append(_Row(f"live checks ({env})", "fail", "not built yet: arrives in Phase 1"))

    table = Table(title=f"FlagTown doctor · {'offline' if offline or not env else env}")
    table.add_column("Check", style="bold")
    table.add_column("", justify="center")
    table.add_column("Detail", overflow="fold")
    for row in rows:
        table.add_row(row.check, _ICONS[row.status], row.detail)
    console.print(table)
    if any(row.status == "fail" for row in rows):
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
