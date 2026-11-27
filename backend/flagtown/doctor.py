"""`flagtown doctor`: one table that says whether FlagTown is ready, and how to fix it if not.

- Offline (`--offline`): Python, config, masked keys, tools, `.env` ignored, API port.
- Live (`--env development`): plus everything the experiment needs in that environment. That
  covers the keys and CLI login, the project and environment, the three flags with labelled
  variations, the segments (evaluated by Flagsmith's own engine for 3 test identities), the
  Hindi override, the `add_to_cart` metric, the running experiment, the warehouse, and an LLM
  ping. Every ❌ names the manual task that fixes it. The probes record no exposures and
  no events.
"""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

import httpx

from flagtown.config import FLAGSMITH_ENVS, FlagsmithEnv, Settings
from flagtown.core.redact import mask, mask_secrets
from flagtown.scenarios import get_scenario

ICONS = {"ok": "✅", "todo": "⏳", "warn": "⚠️", "fail": "❌"}
SEGMENTS = ("budget_students", "slow_network", "hindi_readers")
# Three test identities with boundary values: budget 40 is in budget_students, 41 is not.
SEGMENT_CASES: list[tuple[str, dict[str, Any], set[str]]] = [
    (
        "ft-doctor-seg1",
        {"occupation": "student", "budget_inr": 40, "network": "3g", "preferred_language": "hi"},
        {"budget_students", "slow_network", "hindi_readers"},
    ),
    (
        "ft-doctor-seg2",
        {
            "occupation": "software_engineer",
            "budget_inr": 120,
            "network": "wifi",
            "preferred_language": "en",
        },
        set(),
    ),
    (
        "ft-doctor-seg3",
        {"occupation": "student", "budget_inr": 41, "network": "2g", "preferred_language": "en"},
        {"slow_network"},
    ),
]


@dataclass
class Row:
    check: str
    status: str  # ok | todo | warn | fail
    detail: str


def _short(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code} from {exc.request.url.host}"
    return mask_secrets(f"{type(exc).__name__}: {exc}")[:160]


# ---------------------------------------------------------------------- offline


def listener_on(port: int) -> bool:
    """True if something already accepts connections on localhost:port (IPv4 or IPv6)."""
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, port), timeout=0.3):
                return True
        except OSError:
            continue
    return False


def is_flagtown(port: int) -> bool:
    try:
        body = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=1).json()
    except (httpx.HTTPError, ValueError):
        return False
    return isinstance(body, dict) and {"flagsmith", "llm", "git_sha"} <= set(body)


def tool_row(tool: str, *, required: bool, needed_for: str) -> Row:
    path = shutil.which(tool)
    if path is None:
        return Row(
            f"tool: {tool}",
            "fail" if required else "warn",
            f"not found on PATH (needed for {needed_for})",
        )
    try:
        out = subprocess.run(
            [tool, "--version"], capture_output=True, text=True, timeout=10, check=False
        )
        first_line = (out.stdout or out.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        first_line = path
    return Row(f"tool: {tool}", "ok", first_line)


def key_row(
    name: str, value: str | None, task: str, *, shape: str | None = None, required: bool = False
) -> Row:
    if not value:
        return Row(name, "fail" if required else "todo", f"not set yet ({task})")
    if shape and not value.startswith(shape):
        return Row(
            name,
            "fail" if required else "warn",
            f"set ({mask(value)}) but expected a key starting with {shape} ({task})",
        )
    return Row(name, "ok", f"set ({mask(value)})")


def _secret(value: Any) -> str | None:
    return value.get_secret_value() if value is not None else None


def key_rows(settings: Settings, envs: tuple[FlagsmithEnv, ...], *, required: bool) -> list[Row]:
    rows = [
        key_row(
            f"FLAGSMITH_ENV_KEY_{env.upper()}",
            _secret(settings.flagsmith_env_key(env)),
            "MT-04",
            shape="ser.",
            required=required,
        )
        for env in envs
    ]
    rows.append(
        key_row(
            "FLAGSMITH_ADMIN_API_KEY",
            _secret(settings.flagsmith_admin_api_key),
            "MT-05",
            required=required,
        )
    )
    project = settings.flagsmith_project_id
    rows.append(
        Row("FLAGSMITH_PROJECT_ID", "ok", str(project))
        if project is not None
        else Row("FLAGSMITH_PROJECT_ID", "fail" if required else "todo", "not set yet (MT-05)")
    )
    if settings.llm_provider in ("mock", "ollama"):
        rows.append(Row("LLM_API_KEY", "ok", f"not needed for {settings.llm_provider}"))
    else:
        rows.append(
            key_row("LLM_API_KEY", _secret(settings.llm_api_key), "MT-11", required=required)
        )
    rows.append(
        Row("LLM_MODEL", "ok", f"{settings.llm_provider} · {settings.llm_model}")
        if settings.llm_model
        else Row(
            "LLM_MODEL",
            "fail" if required else "todo",
            f"not set yet for {settings.llm_provider} (MT-11)",
        )
    )
    return rows


def local_rows(settings: Settings) -> list[Row]:
    rows = [
        tool_row("git", required=True, needed_for="commits and gates"),
        tool_row("uv", required=True, needed_for="Python and dependencies"),
        tool_row("make", required=True, needed_for="make targets"),
        tool_row("flagsmith", required=False, needed_for="Phase 1 and the Mayor"),
        tool_row("websocat", required=False, needed_for="Phase 3 stream check"),
        tool_row("cloudflared", required=False, needed_for="Phase 8 tunnel"),
    ]
    ignored = subprocess.run(["git", "check-ignore", "-q", ".env"], capture_output=True).returncode
    rows.append(
        {
            0: Row(".env git-ignored", "ok", "yes"),
            1: Row(".env git-ignored", "fail", "NO: secrets could be committed"),
        }.get(ignored, Row(".env git-ignored", "warn", "not inside a git repo"))
    )
    port = settings.api_port
    if not listener_on(port):
        rows.append(Row(f"API port {port}", "ok", "free"))
    elif is_flagtown(port):
        rows.append(Row(f"API port {port}", "ok", "the FlagTown API is already running here"))
    else:
        rows.append(
            Row(
                f"API port {port}",
                "fail",
                "used by another program: stop it, or set a different API_PORT",
            )
        )
    return rows


def offline_rows(settings: Settings) -> list[Row]:
    return key_rows(settings, FLAGSMITH_ENVS, required=False) + local_rows(settings)


# ---------------------------------------------------------------------- live


def cli_rows(settings: Settings) -> list[Row]:
    from flagtown.flags.cli_runner import cli_available, run_cli

    if not cli_available():
        return [
            Row(
                "Flagsmith CLI",
                "fail",
                "not found on PATH: brew install Flagsmith/tap/flagsmith (MT-12)",
            )
        ]
    version = run_cli(["--version"], settings)
    match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", version.stdout)
    rows = [
        Row(
            "Flagsmith CLI",
            "ok" if match and int(match.group(1)) >= 2 else "fail",
            version.stdout.strip() or version.stderr.strip(),
        )
    ]
    status = run_cli(["auth", "status"], settings)
    first = (status.stdout or status.stderr).strip().splitlines()
    rows.append(
        Row(
            "Flagsmith CLI auth",
            "ok" if status.ok else "fail",
            (first[0] if first else "authenticated")
            if status.ok
            else "not authenticated: run `flagsmith login` (MT-12)",
        )
    )
    return rows


def admin_rows(settings: Settings, env: FlagsmithEnv) -> tuple[list[Row], str | None]:
    from flagtown.flags.admin import AdminApi

    if settings.flagsmith_admin_api_key is None or settings.flagsmith_project_id is None:
        return [
            Row(
                "Flagsmith Admin API",
                "fail",
                "needs FLAGSMITH_ADMIN_API_KEY and FLAGSMITH_PROJECT_ID (MT-05)",
            )
        ], None
    rows: list[Row] = []
    api = AdminApi(settings)
    try:
        try:
            project = api.project()
        except httpx.HTTPError as exc:
            return [
                Row(
                    "Flagsmith project",
                    "fail",
                    f"{_short(exc)}: check FLAGSMITH_PROJECT_ID and the Admin API key (MT-05)",
                )
            ], None
        name = project.get("name", "?")
        rows.append(
            Row(
                "Flagsmith project",
                "ok" if name == "FlagTown" else "warn",
                f"{name} (id {project.get('id')})",
            )
        )
        env_key = api.environment_key(env)
        rows.append(
            Row(
                f"environment {env.capitalize()}",
                "ok" if env_key else "fail",
                f"found (client key {env_key[:4]}…)"
                if env_key
                else f"no environment named {env.capitalize()} in this project (MT-03)",
            )
        )

        features = {f.get("name"): f for f in api.features()}
        layout = features.get(get_scenario(settings.scenario).experiment.flag)
        if layout is None:
            rows.append(
                Row(
                    f"flag {get_scenario(settings.scenario).experiment.flag}",
                    "fail",
                    "missing (run `uv run flagtown provision --env development`)",
                )
            )
        else:
            options = layout.get("multivariate_options") or []
            keys = {o.get("key"): o for o in options}
            unlabelled = [o for o in options if not o.get("key")]
            combo = keys.get(get_scenario(settings.scenario).treatment)
            good = (
                combo is not None
                and combo.get("string_value") == get_scenario(settings.scenario).treatment
                and not unlabelled
            )
            rows.append(
                Row(
                    f"flag {get_scenario(settings.scenario).experiment.flag}",
                    "ok" if good else "fail",
                    f"control {get_scenario(settings.scenario).control} + variation key {get_scenario(settings.scenario).treatment}"
                    if good
                    else f"variation keys {sorted(k for k in keys if k)}; {len(unlabelled)} without a "
                    f"key. Every variation needs a key, or Flagsmith won't count it",
                )
            )
        for flag_name in (settings.flagsmith_festival_flag, settings.flagsmith_language_flag):
            rows.append(
                Row(
                    f"flag {flag_name}",
                    "ok" if flag_name in features else "fail",
                    "exists" if flag_name in features else "missing (flagtown provision)",
                )
            )

        segment_names = {s.get("name") for s in api.segments()}
        missing = [s for s in SEGMENTS if s not in segment_names]
        rows.append(
            Row(
                "segments",
                "fail" if missing else "ok",
                f"missing: {', '.join(missing)} (flagtown provision)"
                if missing
                else ", ".join(SEGMENTS),
            )
        )

        if env_key:
            rows += experiment_rows(api, env_key, settings)
    finally:
        api.close()
    return rows, env_key


def experiment_rows(api: Any, env_key: str, settings: Settings) -> list[Row]:
    rows: list[Row] = []
    event = get_scenario(settings.scenario).experiment.metric_event
    metric = next(
        (m for m in api.metrics(env_key) if (m.get("definition") or {}).get("event") == event), None
    )
    if metric is None:
        rows.append(Row(f"metric {event}", "fail", "no metric for this event (flagtown provision)"))
    else:
        good = metric.get("aggregation") == "occurrence" and metric.get("direction") == "up"
        rows.append(
            Row(
                f"metric {event}",
                "ok" if good else "fail",
                f"{metric.get('name')} · {metric.get('aggregation')} · higher is better"
                if good
                else f"aggregation {metric.get('aggregation')}, direction "
                f"{metric.get('direction')}: needs occurrence + up",
            )
        )
    experiment = next(
        (
            e
            for e in api.experiments(env_key)
            if e.get("name") == get_scenario(settings.scenario).experiment.name
        ),
        None,
    )
    if experiment is None:
        rows.append(
            Row(
                f"experiment {get_scenario(settings.scenario).experiment.name}",
                "fail",
                "not created (flagtown provision)",
            )
        )
    else:
        status = str(experiment.get("status", "?"))
        rows.append(
            Row(
                f"experiment {get_scenario(settings.scenario).experiment.name}",
                "ok" if status == "running" else "fail",
                f"{status} (id {experiment.get('id')})"
                if status == "running"
                else f"status {status}: it must be running (flagtown provision starts it)",
            )
        )
    connections = api.warehouse_connections(env_key)
    if connections:
        first = connections[0]
        rows.append(
            Row(
                "warehouse",
                "ok",
                f"{first.get('type', first.get('warehouse_type', 'connected'))} · "
                f"{first.get('status', '?')}",
            )
        )
    else:
        rows.append(
            Row(
                "warehouse",
                "fail",
                "none: Environment Settings › Warehouse › Flagsmith › Enable (MT-07)",
            )
        )
    return rows


def sdk_rows(settings: Settings, env: FlagsmithEnv, env_key: str | None) -> list[Row]:
    from flagtown.flags import sdk_gateway

    rows: list[Row] = []
    try:
        document = sdk_gateway.environment_document(env, settings)
    except httpx.HTTPError as exc:
        return [Row("server-side key", "fail", f"{_short(exc)}: the key was rejected (MT-04)")]
    doc_key = document.get("api_key")
    if env_key and doc_key and doc_key != env_key:
        rows.append(
            Row(
                "server-side key",
                "fail",
                f"belongs to another environment ({document.get('name') or doc_key[:4]}): "
                f"copy the {env.capitalize()} key (MT-04)",
            )
        )
        return rows
    rows.append(Row("server-side key", "ok", f"works for {document.get('name') or env}"))

    try:
        states = sdk_gateway.environment_flag_states(env, settings)
    except Exception as exc:
        return [*rows, Row("environment flags", "fail", _short(exc))]
    layout = states.get(get_scenario(settings.scenario).experiment.flag)
    rows.append(
        Row(
            f"{get_scenario(settings.scenario).experiment.flag} in {env}",
            "ok" if layout and layout[0] else "fail",
            f"on, default {layout[1]}"
            if layout and layout[0]
            else "off or missing: the experiment flag must be on",
        )
    )
    language = states.get(settings.flagsmith_language_flag)
    rows.append(
        Row(
            f"{settings.flagsmith_language_flag} default",
            "ok" if language and language[1] == "en" else "fail",
            f"{language[1] if language else 'missing'} (expected en)",
        )
    )
    banner = states.get(settings.flagsmith_festival_flag)
    rows.append(
        Row(
            f"{settings.flagsmith_festival_flag}",
            "ok" if banner else "fail",
            f"{'on' if banner[0] else 'off'} · {banner[1]}" if banner else "missing",
        )
    )

    cases = [(identifier, traits) for identifier, traits, _ in SEGMENT_CASES]
    try:
        found = sdk_gateway.identity_segment_names(env, settings, cases)
    except Exception as exc:
        rows.append(Row("segment evaluation", "fail", _short(exc)))
    else:
        for (identifier, traits, expected), names in zip(SEGMENT_CASES, found, strict=True):
            ours = names & set(SEGMENTS)
            summary = (
                f"{traits['occupation']}, ₹{traits['budget_inr']}, {traits['network']}, "
                f"{traits['preferred_language']} → {', '.join(sorted(ours)) or 'none'}"
            )
            rows.append(
                Row(
                    f"segments for {identifier}",
                    "ok" if ours == expected else "fail",
                    summary
                    if ours == expected
                    else f"{summary} (expected {', '.join(sorted(expected)) or 'none'})",
                )
            )
    try:
        hi, en = sdk_gateway.probe_menu_language(env, settings, cases[:2])
    except Exception as exc:
        rows.append(Row("Hindi override", "fail", _short(exc)))
    else:
        good = (hi, en) == ("hi", "en")
        rows.append(
            Row(
                "Hindi override",
                "ok" if good else "fail",
                "hindi_readers → hi, others → en"
                if good
                else f"hindi reader got {hi}, others got {en} (expected hi / en)",
            )
        )
    return rows


def llm_row(settings: Settings) -> Row:
    from flagtown.agents.llm import list_models

    try:
        models = list_models(settings)
    except Exception as exc:
        return Row("LLM ping", "fail", f"{_short(exc)}: check LLM_API_KEY and LLM_BASE_URL (MT-11)")
    if not settings.llm_model:
        return Row(
            "LLM ping",
            "fail",
            f"{settings.llm_provider} answered with {len(models)} models, but LLM_MODEL is "
            f"blank. Some: {', '.join(models[:8])}",
        )
    if settings.llm_model not in models:
        return Row(
            "LLM ping",
            "fail",
            f"{settings.llm_model} isn't among the {len(models)} models this key can use",
        )
    return Row(
        "LLM ping",
        "ok",
        f"{settings.llm_provider} answered · {settings.llm_model} available ({len(models)} models)",
    )


def live_rows(settings: Settings, env: FlagsmithEnv) -> list[Row]:
    rows = key_rows(settings, (env,), required=True) + local_rows(settings)
    rows += cli_rows(settings)
    admin, env_key = admin_rows(settings, env)
    rows += admin
    if settings.flagsmith_env_key(env) is not None:
        rows += sdk_rows(settings, env, env_key)
    if settings.llm_provider == "mock" or settings.llm_api_key is not None:
        rows.append(llm_row(settings))
    return rows


def python_row() -> Row:
    return Row(
        "python", "ok" if sys.version_info[:2] == (3, 12) else "fail", sys.version.split()[0]
    )
