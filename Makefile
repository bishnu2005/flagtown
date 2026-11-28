# FlagTown backend: common tasks. `make help` lists them.
# Python always comes from uv (`uv run …`), never the system interpreter.

SHELL := /bin/bash
.DEFAULT_GOAL := help

P ?=
CONFIRM ?=
ARGS ?=
SIZE ?= 20
MODE ?= mock

.PHONY: help setup dev test lint fmt gate doctor run-dev api-docs ui-setup ui ui-dev ui-check

help: ## List the make targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  make %-8s %s\n", $$1, $$2}'

setup: ## Install deps with uv, create .env from .env.example, install the secret-scan hook
	uv sync
	@if [ ! -f .env ]; then cp .env.example .env && echo "Created .env from .env.example (keys get filled in during MT-04, MT-05, MT-11)."; fi
	@uv run python scripts/sync_env.py
	@if git rev-parse --git-dir >/dev/null 2>&1; then git config core.hooksPath scripts/hooks && echo "Pre-commit secret scan installed (core.hooksPath = scripts/hooks)."; else echo "Not a git repo yet: run 'make setup' again after 'git init'."; fi

dev: ## Run the API with auto-reload on API_HOST:API_PORT (127.0.0.1:8000 by default)
	uv run flagtown serve --reload

test: ## Run every offline test
	uv run pytest -m "not live"

lint: ## Lint and check formatting (ruff)
	uv run ruff check .
	uv run ruff format --check .

fmt: ## Format and auto-fix (ruff)
	uv run ruff format .
	uv run ruff check --fix .

gate: ## Run a phase gate: make gate P=0 [CONFIRM=H1,H2]
	@if [ -z "$(P)" ]; then echo "Usage: make gate P=<phase> [CONFIRM=H1,H2]"; exit 2; fi
	uv run python scripts/gate.py --phase $(P) $(if $(CONFIRM),--confirm $(CONFIRM),)

doctor: ## Check config, keys and tools: make doctor [ARGS="--env development"]
	uv run flagtown doctor $(if $(ARGS),$(ARGS),--offline)

run-dev: ## Run a simulation in Development: make run-dev [SIZE=20] [MODE=mock|live]
	uv run flagtown run --env development --size $(SIZE) --mode $(MODE)

api-docs: ## Regenerate docs/API.md from the OpenAPI schema (Gate 5 checks it's current)
	uv run python scripts/gen_api_docs.py

ui-setup: ## Install the town UI's pinned dependencies (npm cache kept in frontend/.npm-cache)
	cd frontend && npm ci --cache ./.npm-cache --no-audit --no-fund

ui: ## Build the town UI; the API then serves it at http://127.0.0.1:8000/town/
	cd frontend && npm run build

ui-dev: ## Run the UI with hot reload on 127.0.0.1:5173 (needs `make dev` running)
	cd frontend && npm run dev

ui-check: ## Type-check and test the town UI
	cd frontend && npm run check
