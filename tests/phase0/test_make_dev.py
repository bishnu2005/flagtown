"""Gate 0 · `make dev` starts the API and stops cleanly on Ctrl-C (subprocess test).

"Cleanly" means: the server answers /api/health, and after a Ctrl-C (SIGINT to the whole
process group, which is what a terminal sends) it runs the shutdown hook, exits in time, frees
the port and leaves no stray processes. Later phases flush Flagsmith events in that hook.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def has_listener(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def test_make_dev_starts_and_stops_cleanly(tmp_path: Path) -> None:
    port = free_port()
    env = {
        **os.environ,
        "API_PORT": str(port),
        "FLAGTOWN_ENV_FILE": str(REPO_ROOT / ".env.example"),
    }
    log_path = tmp_path / "make-dev.log"
    with log_path.open("w") as log:
        proc = subprocess.Popen(
            ["make", "dev"],
            cwd=REPO_ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,  # own process group, like a terminal job
        )
    try:
        deadline = time.monotonic() + 90
        healthy = False
        while time.monotonic() < deadline and proc.poll() is None:
            try:
                response = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=1)
                if response.status_code == 200:
                    healthy = True
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.3)
        assert healthy, f"server never became healthy:\n{log_path.read_text()}"

        os.killpg(proc.pid, signal.SIGINT)  # Ctrl-C
        proc.wait(timeout=20)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()

    output = log_path.read_text()
    assert "flagtown.startup" in output
    assert "flagtown.shutdown_complete" in output, output
    assert "Traceback" not in output, output
    assert not has_listener(port), "port still open after shutdown"

    stray_deadline = time.monotonic() + 5
    while group_alive(proc.pid) and time.monotonic() < stray_deadline:
        time.sleep(0.2)
    assert not group_alive(proc.pid), "stray processes left in the dev server's process group"
