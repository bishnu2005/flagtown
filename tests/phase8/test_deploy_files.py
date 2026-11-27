"""Gate 8 · deployment files, checked statically. The image build itself is not run here: the
user asked that nothing outside the project folder be changed (D-032)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (REPO_ROOT / "Dockerfile").read_text()


def test_the_dockerfile_is_slim_pinned_and_non_root() -> None:
    assert (
        DOCKERFILE.splitlines()[3] == "FROM python:3.12-slim"
        or "FROM python:3.12-slim\n" in DOCKERFILE
    )
    assert "ghcr.io/astral-sh/uv:0.13.10" in DOCKERFILE  # uv pinned to the version used here
    assert "uv sync --frozen --no-dev" in DOCKERFILE  # exactly uv.lock, no dev tools
    user_line = DOCKERFILE.index("USER flagtown")
    assert user_line > DOCKERFILE.index("uv sync") and "useradd" in DOCKERFILE
    assert "EXPOSE 8000" in DOCKERFILE and "/api/health" in DOCKERFILE
    assert "STALL_ENVIRONMENT=calibration" in DOCKERFILE
    assert 'CMD ["flagtown", "serve"]' in DOCKERFILE


def test_secrets_and_local_data_stay_out_of_the_image() -> None:
    ignored = (REPO_ROOT / ".dockerignore").read_text().split()
    for entry in (".env", "data/*.db", "runs", ".venv", ".git", "frontend/node_modules"):
        assert entry in ignored, entry
    assert "!.env.example" in ignored
    assert "COPY .env " not in DOCKERFILE and "COPY . ." not in DOCKERFILE


def test_compose_runs_the_image_with_the_users_env_and_volumes() -> None:
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text())
    service = compose["services"]["flagtown"]
    assert service["build"] == "." and "8000:8000" in service["ports"]
    assert service["env_file"] == ".env"
    assert {v.split(":")[1] for v in service["volumes"]} == {"/app/var", "/app/runs"}


def test_deploy_doc_covers_tunnel_docker_and_hosts() -> None:
    text = (REPO_ROOT / "docs" / "DEPLOY.md").read_text()
    for needle in (
        "cloudflared tunnel --url http://localhost:8000",
        "/stall",
        "docker run --env-file .env -p 8000:8000 flagtown",
        "docker compose up --build",
        "Render",
        "Railway",
        "SQLite is ephemeral",
        "STALL_ENVIRONMENT",
    ):
        assert needle in text, needle


def test_the_docker_image_builds() -> None:
    if shutil.which("docker") is None:
        pytest.skip("Docker is not installed: not applicable (Part C, Gate 8)")
    pytest.skip(
        "not run: the user asked that nothing outside the project folder be changed, and a "
        "build writes into Docker's storage (D-032). Build with `docker build -t flagtown .`"
    )
    subprocess.run(["docker", "build", "-t", "flagtown", "."], cwd=REPO_ROOT, check=True)
