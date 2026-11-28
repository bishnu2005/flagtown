# FlagTown backend. python:3.12-slim, dependencies installed from uv.lock, runs as a non-root user.
# Defaults come from .env.example inside the image, so only secrets (Flagsmith and LLM keys) and
# overrides need setting, as environment variables or with `docker run --env-file .env`.
# The town UI (frontend/) is built in a Node stage and served by the API at /town/.
FROM node:22.11.0-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

ARG GIT_SHA=unknown
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH=/app/.venv/bin:$PATH \
    GIT_SHA=$GIT_SHA

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE .env.example ./
COPY backend ./backend
RUN uv sync --frozen --no-dev
COPY data/personas.v2.json ./data/personas.v2.json
COPY samples ./samples
COPY --from=ui /ui/dist ./frontend/dist

RUN useradd --create-home --uid 10001 flagtown \
    && mkdir -p /app/runs /app/var \
    && chown -R flagtown /app/runs /app/var
USER flagtown

ENV FLAGTOWN_ENV_FILE=/app/.env.example \
    API_HOST=0.0.0.0 \
    API_PORT=8000 \
    DATABASE_URL=sqlite:////app/var/flagtown.db \
    RUNS_DIR=/app/runs \
    STALL_ENVIRONMENT=calibration

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["flagtown", "serve"]
