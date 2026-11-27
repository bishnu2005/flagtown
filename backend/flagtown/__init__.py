"""FlagTown backend: AI citizens that pre-flight A/B tests through Flagsmith Experimentation."""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

try:
    __version__ = version("flagtown")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0.0.0+unknown"


@lru_cache(maxsize=1)
def git_sha() -> str:
    """Short commit sha of the running code: $GIT_SHA (Docker builds), else `git rev-parse`."""
    if sha := os.environ.get("GIT_SHA", "").strip():
        return sha[:12]
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return result.stdout.strip() or "unknown"
