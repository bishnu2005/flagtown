"""docs/API.md, generated from the app itself (Gate 5 diffs it against a fresh render).

REST endpoints come from the OpenAPI schema FastAPI builds, and their models are listed there.
The WebSocket protocol isn't part of OpenAPI, so its section is rendered from
`core.events.EVENT_TYPES`. Run `make api-docs` after changing an endpoint.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute, APIWebSocketRoute
from starlette.routing import BaseRoute

from flagtown.core.events import EVENT_TYPES

DOC_PATHS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}


def walk_routes(routes: Iterable[BaseRoute], prefix: str = "") -> Iterator[tuple[str, BaseRoute]]:
    """Every route with its full path. FastAPI 0.165 keeps included routers as wrappers."""
    for route in routes:
        inner = getattr(route, "original_router", None)
        if inner is not None:
            context = getattr(route, "include_context", None)
            yield from walk_routes(inner.routes, prefix + (getattr(context, "prefix", "") or ""))
        else:
            yield prefix + getattr(route, "path", ""), route


def app_routes(app: FastAPI) -> list[tuple[str, str, BaseRoute]]:
    """(method, path, route) for every REST route (HEAD dropped) and ("WS", path, route)."""
    found: list[tuple[str, str, BaseRoute]] = []
    for path, route in walk_routes(app.routes):
        if path in DOC_PATHS:
            continue
        if isinstance(route, APIRoute):
            found += [(m, path, route) for m in sorted(route.methods) if m != "HEAD"]
        elif isinstance(route, APIWebSocketRoute):
            found.append(("WS", path, route))
    return found


def _type_text(schema: dict[str, Any] | None) -> str:
    """A JSON-schema type as short plain text: `RunSummary`, `list[ReasonCount]`, `string or null`."""
    if not schema:
        return "any"
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in schema:
        return " or ".join(_type_text(s) for s in schema["anyOf"])
    if "enum" in schema:
        return " / ".join(json.dumps(v, ensure_ascii=False) for v in schema["enum"])
    if "const" in schema:
        return json.dumps(schema["const"], ensure_ascii=False)
    kind = schema.get("type", "object")
    if kind == "array":
        if "prefixItems" in schema:
            return "[" + ", ".join(_type_text(s) for s in schema["prefixItems"]) + "]"
        return f"list[{_type_text(schema.get('items'))}]"
    if kind == "object" and isinstance(schema.get("additionalProperties"), dict):
        return f"map[string → {_type_text(schema['additionalProperties'])}]"
    return str(kind)


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _params(operation: dict[str, Any]) -> str:
    parts = []
    for p in operation.get("parameters", []):
        if p.get("in") != "query":
            continue
        schema = p.get("schema", {})
        bits = [_type_text(schema)]
        if "default" in schema:
            bits.append(f"default {json.dumps(schema['default'])}")
        for key, label in (("minimum", "≥"), ("maximum", "≤")):
            if key in schema:
                bits.append(f"{label}{schema[key]}")
        if p.get("required"):
            bits.append("required")
        parts.append(f"`{p['name']}`: {', '.join(bits)}")
    return _cell("<br>".join(parts)) or "—"


def _body(operation: dict[str, Any]) -> str:
    content = (operation.get("requestBody") or {}).get("content", {})
    schema = content.get("application/json", {}).get("schema")
    return f"`{_type_text(schema)}`" if schema else "—"


def _response(operation: dict[str, Any]) -> tuple[str, str]:
    for status, response in sorted(operation.get("responses", {}).items()):
        if status.startswith("2"):
            schema = response.get("content", {}).get("application/json", {}).get("schema")
            return status, (f"`{_type_text(schema)}`" if schema else "—")
    return "—", "—"


def _model_table(model: dict[str, Any]) -> list[str]:
    required = set(model.get("required", []))
    rows = ["| Field | Type | Required | Notes |", "|---|---|---|---|"]
    for name, prop in model.get("properties", {}).items():
        notes = []
        if prop.get("description"):
            notes.append(prop["description"])
        for key, label in (
            ("minimum", "≥"),
            ("maximum", "≤"),
            ("minLength", "min length "),
            ("maxLength", "max length "),
            ("minItems", "min items "),
            ("maxItems", "max items "),
            ("pattern", "pattern "),
        ):
            if key in prop:
                notes.append(f"{label}{prop[key]}")
        if "default" in prop and prop["default"] is not None:
            notes.append(f"default {json.dumps(prop['default'], ensure_ascii=False)}")
        rows.append(
            f"| `{name}` | {_cell(_type_text(prop))} | {'yes' if name in required else 'no'} | "
            f"{_cell('; '.join(notes))} |"
        )
    return rows


HEADER = """# FlagTown API

*Generated from the app's OpenAPI schema by `make api-docs`. Don't edit this file by hand: Gate 5
regenerates it and fails if it differs.*

- Base URL: `http://127.0.0.1:8000` (`make dev`). Interactive docs are served at `/docs`, and the
  raw schema at `/openapi.json`.
- JSON with snake_case keys, and ISO-8601 UTC timestamps (`2026-11-28T09:30:00.123456Z`).
- Every error has the same shape:

```json
{ "error": { "code": "run_not_found", "message": "No run run_20261128-0930_dev_ab3k." } }
```

Error codes include `validation_error` (422), `bad_request` (400), `not_found` /
`run_not_found` / `citizen_not_found` / `decision_not_found` (404), `run_conflict` /
`budget_exceeded` (409), `integrity_error` (403, an experiment-integrity rule, A6),
`unknown_items` (422), `not_configured` (503) and `flagsmith_unavailable` (502).
"""

WS_SECTION = """## WebSocket: `WS /ws/runs/{run_id}?replay=false&speed=1`

- **Live run:** a `snapshot` event first, then every event as it happens, until the run ends.
- **Finished run:** the `snapshot`, then the socket closes.
- **`replay=true`:** the recording re-streamed with its original relative timing ÷ `speed`
  (0.25–8). It never calls Flagsmith or the LLM. The committed sample in `samples/demo-run/`
  replays this way on a fresh clone.
- **Unknown run:** an `error` message, then close code 4404.

Every message has the same envelope:

```json
{ "seq": 1042, "type": "citizen.decided", "run_id": "run_20261128-0930_dev_ab3k",
  "ts": "2026-11-28T09:31:07.512000Z", "citizen_id": "c0042", "data": { } }
```

| Event type | `data` |
|---|---|
"""


def render_api_markdown(app: FastAPI) -> str:
    schema = app.openapi()
    lines = [HEADER, "## REST endpoints", ""]
    lines.append("| Endpoint | Summary | Query parameters | Request body | Response |")
    lines.append("|---|---|---|---|---|")
    operations = []
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            operations.append((path, method.upper(), operation))
    for path, method, operation in operations:
        status, response = _response(operation)
        lines.append(
            f"| `{method} {path}` | {_cell(operation.get('summary', ''))} | {_params(operation)} | "
            f"{_body(operation)} | {status} {response} |"
        )
    lines += ["", WS_SECTION.rstrip("\n")]
    for event_type, data in EVENT_TYPES.items():
        lines.append(f"| `{event_type}` | {data} |")
    ws_routes = [path for method, path, _ in app_routes(app) if method == "WS"]
    lines += ["", "WebSocket routes: " + ", ".join(f"`WS {p}`" for p in ws_routes), ""]
    lines += ["## Models", ""]
    lines.append("Request and response models, from the OpenAPI schema.")
    lines.append("")
    for name, model in sorted(schema.get("components", {}).get("schemas", {}).items()):
        if name in ("HTTPValidationError", "ValidationError"):
            continue  # FastAPI's own 422 shape; ours is the error envelope above
        lines += [f"### `{name}`", ""]
        if model.get("description"):
            lines += [model["description"].strip(), ""]
        lines += [*_model_table(model), ""]
    return "\n".join(lines).rstrip("\n") + "\n"
