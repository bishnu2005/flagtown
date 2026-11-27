"""Run the Flagsmith CLI (v2) with FlagTown's settings, never printing a credential.

- `FLAGSMITH_API_KEY` (the CLI's static Admin API credential) comes from our
  FLAGSMITH_ADMIN_API_KEY. Without it, the CLI uses its `flagsmith login` session.
- Our FLAGSMITH_API_URL is dropped when it's blank: the CLI reads the same variable, and an
  empty value would replace its SaaS default (D-002).
- `FLAGSMITH_NO_INPUT=1`, so a missing input fails instead of opening a prompt or a browser.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass

from flagtown.config import Settings
from flagtown.core.redact import mask_secrets
from flagtown.flags.admin import admin_base_url


@dataclass(frozen=True)
class CliResult:
    command: str  # exactly what ran, credentials not included (they travel in env vars)
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def cli_available() -> bool:
    return shutil.which("flagsmith") is not None


def cli_env(settings: Settings, *, environment_key: str | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env.pop("FLAGSMITH_API_URL", None)
    if settings.flagsmith_api_url:
        env["FLAGSMITH_API_URL"] = admin_base_url(settings)
    if settings.flagsmith_admin_api_key is not None:
        env["FLAGSMITH_API_KEY"] = settings.flagsmith_admin_api_key.get_secret_value()
    if settings.flagsmith_project_id is not None:
        env["FLAGSMITH_PROJECT"] = str(settings.flagsmith_project_id)
    if environment_key:
        env["FLAGSMITH_ENVIRONMENT"] = environment_key
    env["FLAGSMITH_NO_INPUT"] = "1"
    return env


def run_cli(
    args: list[str],
    settings: Settings,
    *,
    environment_key: str | None = None,
    stdin: str | None = None,
    timeout: float = 60,
) -> CliResult:
    command = shlex.join(["flagsmith", *args])
    try:
        proc = subprocess.run(
            ["flagsmith", *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=cli_env(settings, environment_key=environment_key),
            check=False,
        )
    except FileNotFoundError:
        return CliResult(command, 127, "", "flagsmith CLI not found on PATH (MT-12)")
    except subprocess.TimeoutExpired:
        return CliResult(command, 124, "", f"timed out after {timeout:.0f}s")
    return CliResult(command, proc.returncode, mask_secrets(proc.stdout), mask_secrets(proc.stderr))
