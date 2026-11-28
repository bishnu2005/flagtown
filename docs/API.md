# FlagTown API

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

## REST endpoints

| Endpoint | Summary | Query parameters | Request body | Response |
|---|---|---|---|---|
| `GET /api/health` | Liveness and configuration status | — | — | 200 `HealthResponse` |
| `GET /api/scenarios` | The scenario packs a run can use | — | — | 200 `list[ScenarioInfo]` |
| `GET /api/config` | Experiment, flags, prompt and model | `scenario`: string or null | — | 200 `ConfigResponse` |
| `GET /api/citizens` | Citizens, with their computed segments | `limit`: integer, default 50, ≥1, ≤400<br>`offset`: integer, default 0, ≥0<br>`segment`: string or null | — | 200 `CitizenPage` |
| `GET /api/citizens/{citizen_id}` | One citizen and every decision they made | — | — | 200 `CitizenDetail` |
| `GET /api/runs` | List runs, newest first | — | — | 200 `list[RunSummary]` |
| `POST /api/runs` | Start a run | — | `StartRunRequest` | 201 `StartRunResponse` |
| `GET /api/runs/{run_id}` | One run: status and counts | — | — | 200 `RunSummary` |
| `POST /api/runs/{run_id}/stop` | Stop gracefully: citizens already in flight finish | — | — | 202 `StartRunResponse` |
| `GET /api/runs/{run_id}/stats` | Local-mirror stats (B14), plus the official Flagsmith result once recorded | `segment`: string or null | — | 200 `RunStatsResponse` |
| `GET /api/runs/{run_id}/decisions` | The run's decisions, filtered (summaries: the detail has the snapshot) | `variant`: string or null<br>`decision`: string or null<br>`segment`: string or null<br>`limit`: integer, default 100, ≥1, ≤400<br>`offset`: integer, default 0, ≥0 | — | 200 `DecisionPage` |
| `GET /api/runs/{run_id}/decisions/{citizen_id}` | One decision in full: snapshot text, the menu as rendered, model and prompt | — | — | 200 `DecisionDetail` |
| `POST /api/runs/{run_id}/flagsmith-result` | Record the official Flagsmith result for this run | — | `FlagsmithResultIn` | 201 `FlagsmithResultOut` |
| `GET /api/world` | Festival banner and default language | `environment`: "development" / "production" / "calibration", default "development" | — | 200 `WorldResponse` |
| `GET /api/stall/menu` | The visitor's menu (records the exposure) | `identifier`: string, required<br>`environment`: "development" / "production" / "calibration", required | — | 200 `MenuResponse` |
| `POST /api/stall/cart` | Add to cart: sends add_to_cart | — | `CartRequest` | 200 `CartResponse` |
| `GET /stall` | The calibration page for real people | — | — | 200 — |
| `POST /api/mayor/brief/{run_id}` | Generate the Mayor's memo and proposals for a finished run | `use_llm`: boolean, default true | — | 201 `BriefResponse` |
| `GET /api/mayor/memos` | A run's memos, newest first | `run_id`: string, required | — | 200 `list[MemoOut]` |
| `GET /api/mayor/memos/{memo_id}` | One memo | — | — | 200 `MemoOut` |
| `GET /api/mayor/proposals` | Proposals, newest first | `status`: string or null<br>`run_id`: string or null | — | 200 `list[ProposalOut]` |
| `POST /api/mayor/proposals/{proposal_id}/approve` | Approve (Production needs the typed environment name) | — | `ApproveRequest` | 200 `ProposalOut` |
| `POST /api/mayor/proposals/{proposal_id}/reject` | Reject | — | `RejectRequest` | 200 `ProposalOut` |
| `POST /api/mayor/proposals/{proposal_id}/execute` | Run an approved proposal (dry_run: show the exact commands, change nothing) | — | `ExecuteRequest` | 200 `ExecutionOut` |
| `GET /api/audit` | Audit log, newest first | `limit`: integer, default 100, ≥1, ≤500 | — | 200 `list[AuditOut]` |
| `GET /api/samples` | Committed real recordings to replay | — | — | 200 `list[SampleOut]` |
| `POST /api/samples/{run_id}/import` | Load a committed recording into the database (decision details, the Mayor) | — | — | 200 `RunSummary` |

## WebSocket: `WS /ws/runs/{run_id}?replay=false&speed=1`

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
| `snapshot` | Sent first on connect: `{run, stats, decisions}` (run info, current stats, last 50 decisions) |
| `run.started` | `{environment, population_size, mode, model, prompt_version}` (+ `resumed`, `remaining` on a resume) |
| `citizen.spawned` | `{name, avatar_seed, home_tile, traits_summary: {occupation, age_band, budget_inr, network, preferred_language}}` |
| `citizen.assigned` | `{variant, language, banner_text}` |
| `citizen.thinking` | `{glance_thought}` |
| `citizen.decided` | `{decision, items, cart_value_inr, final_thought, reason_tags, confidence, latency_ms}` |
| `citizen.left` | `{}` |
| `citizen.error` | `{stage, message}`: stage is assign, decide, validate, track or budget |
| `citizen.excluded` | `{reason}`: Flagsmith didn't enrol this identity |
| `stats.updated` | The run's stats (same shape as GET /api/runs/{run_id}/stats, without `flagsmith_result`), about every 2 s |
| `world.flags_changed` | `{festival_banner: {enabled, text}}` |
| `run.completed` | `{totals, status}`: status is completed, stopped or paused |
| `run.failed` | `{message}` |
| `mayor.memo_ready` | `{memo_id}` |
| `proposal.created` | `{proposal}` |
| `proposal.updated` | `{proposal}` |

WebSocket routes: `WS /ws/runs/{run_id}`

## Models

Request and response models, from the OpenAPI schema.

### `ApproveRequest`

| Field | Type | Required | Notes |
|---|---|---|---|
| `approver` | string | yes | min length 1; max length 80 |
| `confirm_environment` | string or null | no | The proposal's environment, typed; required (exactly) for production |
| `experiment_ended` | boolean | no | Required true for set_winner_value: the experiment has ended (MT-14); default false |

### `AttemptOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `command` | string | yes |  |
| `via` | "flagsmith-cli" / "admin-api" / "dry-run" | yes |  |
| `outcome` | "ok" / "error" / "dry_run" | yes |  |
| `detail` | string or null | yes |  |

### `AuditOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `id` | integer | yes |  |
| `at` | string | yes |  |
| `actor` | string | yes |  |
| `action` | string | yes |  |
| `proposal_id` | string or null | yes |  |
| `environment` | string or null | yes |  |
| `command` | string or null | yes |  |
| `outcome` | string | yes |  |
| `detail` | string or null | yes |  |
| `dry_run` | boolean | yes |  |

### `BannerOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `enabled` | boolean | yes |  |
| `text` | string or null | yes |  |

### `BriefResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `memo` | MemoOut | yes |  |
| `proposals` | list[ProposalOut] | yes |  |

### `CartRequest`

| Field | Type | Required | Notes |
|---|---|---|---|
| `identifier` | string | yes | pattern ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$ |
| `environment` | "development" / "production" / "calibration" | yes |  |
| `items` | list[string] | yes | min items 1; max items 20 |

### `CartResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `cart_value_inr` | integer | yes |  |
| `tracked` | boolean | yes | False when this visitor already converted (one per visitor) |

### `CitizenDecisionOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `run_id` | string | yes |  |
| `environment` | string | yes |  |
| `mode` | string | yes |  |
| `run_status` | string | yes |  |
| `status` | string | yes |  |
| `variant` | string or null | yes |  |
| `decision` | string or null | yes |  |
| `items` | list[string] | yes |  |
| `cart_value_inr` | integer | yes |  |
| `final_thought` | string or null | yes |  |
| `reason_tags` | list[string] | yes |  |
| `created_at` | string or null | yes |  |

### `CitizenDetail`

| Field | Type | Required | Notes |
|---|---|---|---|
| `citizen_id` | string | yes |  |
| `name` | string | yes |  |
| `avatar_seed` | integer | yes |  |
| `home_tile` | [integer, integer] | yes | min items 2; max items 2 |
| `traits` | Traits | yes |  |
| `segments` | list[string] | yes |  |
| `decisions` | list[CitizenDecisionOut] | yes |  |

### `CitizenOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `citizen_id` | string | yes |  |
| `name` | string | yes |  |
| `avatar_seed` | integer | yes |  |
| `home_tile` | [integer, integer] | yes | min items 2; max items 2 |
| `traits` | Traits | yes |  |
| `segments` | list[string] | yes |  |

### `CitizenPage`

| Field | Type | Required | Notes |
|---|---|---|---|
| `total` | integer | yes |  |
| `limit` | integer | yes |  |
| `offset` | integer | yes |  |
| `segment` | string or null | yes |  |
| `citizens` | list[CitizenOut] | yes |  |

### `ConfigResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `environments` | list[string] | yes |  |
| `scenario` | string | yes |  |
| `experiment` | ExperimentInfo | yes |  |
| `flags` | FlagKeys | yes |  |
| `segments` | list[string] | yes |  |
| `prompt` | PromptInfo | yes |  |
| `llm` | LlmInfo | yes |  |
| `population` | PopulationInfo | yes |  |

### `DecisionDetail`

| Field | Type | Required | Notes |
|---|---|---|---|
| `citizen_id` | string | yes |  |
| `identifier` | string | yes |  |
| `status` | "decided" / "excluded" / "error" | yes |  |
| `segments` | list[string] | yes |  |
| `variant` | string or null | yes |  |
| `variant_key` | string or null | yes |  |
| `language` | string or null | yes |  |
| `banner_text` | string or null | yes |  |
| `decision` | "add_to_cart" / "leave" or null | yes |  |
| `items` | list[string] | yes |  |
| `cart_value_inr` | integer | yes |  |
| `glance_thought` | string or null | yes |  |
| `final_thought` | string or null | yes |  |
| `reason_tags` | list[string] | yes |  |
| `confidence` | number or null | yes |  |
| `latency_ms` | integer or null | yes |  |
| `tracked` | boolean | yes |  |
| `excluded_reason` | string or null | yes |  |
| `error_stage` | string or null | yes |  |
| `created_at` | string or null | yes |  |
| `run_id` | string | yes |  |
| `error_message` | string or null | yes |  |
| `snapshot_text` | string or null | yes |  |
| `snapshot_sha256` | string or null | yes |  |
| `snapshot_text_english` | string or null | yes | When the citizen read another language: the same page rendered in English, for people reading the decision (the citizen saw snapshot_text) |
| `menu` | object or null | yes |  |
| `menu_english` | object or null | yes | The same menu in English when the citizen read another language |
| `model` | string or null | yes |  |
| `temperature` | number or null | yes |  |
| `prompt_version` | string or null | yes |  |
| `prompt_sha256` | string or null | yes |  |
| `usage` | object or null | yes |  |

### `DecisionPage`

| Field | Type | Required | Notes |
|---|---|---|---|
| `run_id` | string | yes |  |
| `total` | integer | yes |  |
| `limit` | integer | yes |  |
| `offset` | integer | yes |  |
| `decisions` | list[DecisionSummary] | yes |  |

### `DecisionSummary`

| Field | Type | Required | Notes |
|---|---|---|---|
| `citizen_id` | string | yes |  |
| `identifier` | string | yes |  |
| `status` | "decided" / "excluded" / "error" | yes |  |
| `segments` | list[string] | yes |  |
| `variant` | string or null | yes |  |
| `variant_key` | string or null | yes |  |
| `language` | string or null | yes |  |
| `banner_text` | string or null | yes |  |
| `decision` | "add_to_cart" / "leave" or null | yes |  |
| `items` | list[string] | yes |  |
| `cart_value_inr` | integer | yes |  |
| `glance_thought` | string or null | yes |  |
| `final_thought` | string or null | yes |  |
| `reason_tags` | list[string] | yes |  |
| `confidence` | number or null | yes |  |
| `latency_ms` | integer or null | yes |  |
| `tracked` | boolean | yes |  |
| `excluded_reason` | string or null | yes |  |
| `error_stage` | string or null | yes |  |
| `created_at` | string or null | yes |  |

### `ExecuteRequest`

| Field | Type | Required | Notes |
|---|---|---|---|
| `actor` | string | yes | min length 1; max length 80 |
| `dry_run` | boolean | no | default false |

### `ExecutionOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `proposal` | ProposalOut | yes |  |
| `dry_run` | boolean | yes |  |
| `attempts` | list[AttemptOut] | yes |  |

### `ExperimentInfo`

| Field | Type | Required | Notes |
|---|---|---|---|
| `name` | string | yes |  |
| `hypothesis` | string | yes |  |
| `flag` | string | yes |  |
| `metric_event` | string | yes |  |
| `variants` | list[VariantInfo] | yes |  |
| `split` | string | yes |  |
| `rollout_percent` | integer | yes |  |

### `FlagKeys`

| Field | Type | Required | Notes |
|---|---|---|---|
| `experiment` | string | yes |  |
| `festival_banner` | string | yes |  |
| `menu_language` | string | yes |  |

### `FlagsmithKeys`

| Field | Type | Required | Notes |
|---|---|---|---|
| `development` | "configured" / "not_configured" | yes |  |
| `production` | "configured" / "not_configured" | yes |  |
| `calibration` | "configured" / "not_configured" | yes |  |

### `FlagsmithResultIn`

The official result: typed in from the dashboard, or fetched from Flagsmith's API.

| Field | Type | Required | Notes |
|---|---|---|---|
| `source` | "entered_from_dashboard" / "flagsmith_api" | no | default "entered_from_dashboard" |
| `experiment_id` | integer or null | no |  |
| `variants` | map[string → VariantResultIn] | yes |  |
| `win_probability` | map[string → number] or null | no |  |
| `winner` | string or null | no |  |
| `entered_by` | string or null | no |  |
| `notes` | string or null | no |  |
| `raw` | object or null | no | Flagsmith's own payload, when fetched |

### `FlagsmithResultOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `id` | integer | yes |  |
| `run_id` | string | yes |  |
| `experiment_id` | integer or null | yes |  |
| `source` | "flagsmith_api" / "entered_from_dashboard" | yes |  |
| `recorded_at` | string | yes |  |
| `result` | object | yes |  |

### `Guardrail`

| Field | Type | Required | Notes |
|---|---|---|---|
| `felt_pushy_rate` | map[string → number or null] | yes |  |

### `HealthResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `status` | "ok" | yes |  |
| `version` | string | yes |  |
| `git_sha` | string | yes |  |
| `flagsmith` | FlagsmithKeys | yes |  |
| `llm` | LlmStatus | yes |  |

### `LlmInfo`

| Field | Type | Required | Notes |
|---|---|---|---|
| `provider` | string | yes |  |
| `model` | string or null | yes |  |
| `temperature` | number | yes |  |

### `LlmStatus`

| Field | Type | Required | Notes |
|---|---|---|---|
| `provider` | string | yes |  |
| `model` | string or null | yes |  |
| `configured` | boolean | yes |  |

### `MemoOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `memo_id` | string | yes |  |
| `run_id` | string | yes |  |
| `markdown` | string | yes |  |
| `facts` | object | yes |  |
| `created_at` | string | yes |  |
| `source` | "llm" / "template_fallback" / "template" | yes |  |
| `model` | string or null | yes |  |

### `MenuItemOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `id` | string | yes |  |
| `name` | string | yes |  |
| `price_inr` | integer | yes |  |
| `description` | string | yes |  |
| `cta` | string | yes |  |
| `one_tap` | boolean | yes |  |

### `MenuResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `variant` | string | yes |  |
| `language` | string | yes |  |
| `banner` | string or null | yes |  |
| `sections` | list[MenuSectionOut] | yes |  |
| `identifier` | string | yes |  |
| `environment` | string | yes |  |
| `in_experiment` | boolean | yes |  |

### `MenuSectionOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `id` | string | yes |  |
| `title` | string | yes |  |
| `items` | list[MenuItemOut] | yes |  |

### `PopulationInfo`

| Field | Type | Required | Notes |
|---|---|---|---|
| `default_size` | integer | yes |  |
| `seed` | integer | yes |  |
| `persona_file` | string | yes |  |
| `sha256` | string | yes |  |

### `PromptInfo`

| Field | Type | Required | Notes |
|---|---|---|---|
| `version` | string | yes |  |
| `sha256` | string | yes |  |
| `render_sha256` | string | yes |  |

### `ProposalOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `id` | string | yes |  |
| `run_id` | string or null | yes |  |
| `memo_id` | string or null | yes |  |
| `kind` | "set_winner_value" / "create_followup_flag" / "toggle_flag" | yes |  |
| `title` | string | yes |  |
| `rationale` | string | yes |  |
| `environment` | string | yes |  |
| `risk` | string | yes |  |
| `reversible` | boolean | yes |  |
| `commands` | list[string] | yes | Exact commands, verbatim: what runs is what you see |
| `status` | "pending" / "approved" / "rejected" / "executed" / "failed" | yes |  |
| `created_at` | string | yes |  |
| `decided_by` | string or null | yes |  |
| `decided_at` | string or null | yes |  |
| `executed_at` | string or null | yes |  |
| `result` | object or null | yes |  |
| `confirm_with` | string | yes | What the approver types as confirm_environment to approve it (B15.4) |
| `needs_experiment_ended` | boolean | yes | Approval needs experiment_ended: true (the experiment was ended, MT-14) |

### `Quality`

| Field | Type | Required | Notes |
|---|---|---|---|
| `over_budget_carts` | map[string → integer or null] | yes |  |
| `budget_repairs` | map[string → integer] | yes |  |
| `over_budget_errors` | map[string → integer] | yes |  |

### `ReasonCount`

| Field | Type | Required | Notes |
|---|---|---|---|
| `tag` | string | yes |  |
| `count` | integer | yes |  |

### `RejectRequest`

| Field | Type | Required | Notes |
|---|---|---|---|
| `approver` | string | yes | min length 1; max length 80 |
| `reason` | string or null | no |  |

### `RunStatsResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `run_id` | string | yes |  |
| `label` | "local mirror" | yes |  |
| `segment` | string | yes |  |
| `totals` | StatsTotals | yes |  |
| `variants` | map[string → VariantStats] | yes |  |
| `segments` | map[string → map[string → VariantStats]] | yes |  |
| `top_reasons` | map[string → list[ReasonCount]] | yes |  |
| `guardrail` | Guardrail | yes |  |
| `quality` | Quality | yes |  |
| `flagsmith_result` | FlagsmithResultOut or null | yes |  |

### `RunSummary`

| Field | Type | Required | Notes |
|---|---|---|---|
| `run_id` | string | yes |  |
| `label` | string | yes | A name for people: "Run 3", "Test run 1", "Recording: demo run" |
| `scenario` | string | yes |  |
| `environment` | string | yes |  |
| `mode` | string | yes |  |
| `status` | string | yes |  |
| `population_size` | integer | yes |  |
| `model` | string or null | yes |  |
| `prompt_version` | string or null | yes |  |
| `created_at` | string | yes |  |
| `started_at` | string or null | yes |  |
| `ended_at` | string or null | yes |  |
| `counts` | object | yes |  |

### `SampleOut`

| Field | Type | Required | Notes |
|---|---|---|---|
| `run_id` | string | yes |  |
| `label` | string | yes | A name for people, e.g. "Recording: demo run" |
| `folder` | string | yes |  |
| `scenario` | string | yes |  |
| `environment` | string | yes |  |
| `mode` | string | yes |  |
| `status` | string | yes |  |
| `population_size` | integer | yes |  |
| `model` | string or null | yes |  |
| `prompt_version` | string or null | yes |  |
| `started_at` | string or null | yes |  |
| `ended_at` | string or null | yes |  |
| `totals` | map[string → integer] | yes |  |
| `events` | integer | yes |  |

### `ScenarioInfo`

| Field | Type | Required | Notes |
|---|---|---|---|
| `key` | string | yes |  |
| `name` | string | yes |  |
| `description` | string | yes |  |
| `experiment` | string | yes |  |
| `flag` | string | yes |  |
| `metric_event` | string | yes |  |
| `variants` | list[string] | yes |  |
| `items` | integer | yes |  |
| `sha256` | string | yes |  |

### `StartRunRequest`

| Field | Type | Required | Notes |
|---|---|---|---|
| `environment` | "development" / "production" / "calibration" | yes |  |
| `population_size` | integer | yes | ≥1.0; ≤400.0 |
| `mode` | "live" / "mock" | yes |  |
| `scenario` | string or null | no | A scenario pack key (GET /api/scenarios); default: the configured one |

### `StartRunResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `run_id` | string | yes |  |
| `status` | string | yes |  |

### `StatsTotals`

| Field | Type | Required | Notes |
|---|---|---|---|
| `citizens` | integer | yes |  |
| `assigned` | integer | yes |  |
| `decided` | integer | yes |  |
| `conversions` | integer | yes |  |
| `errors` | integer | yes |  |
| `excluded` | integer | yes |  |
| `untracked_conversions` | integer | yes |  |

### `Traits`

| Field | Type | Required | Notes |
|---|---|---|---|
| `age` | integer | yes | ≥16.0; ≤75.0 |
| `age_band` | "teen" / "young_adult" / "adult" / "senior" | yes |  |
| `occupation` | "student" / "software_engineer" / "auto_driver" / "shopkeeper" / "homemaker" / "nurse" / "teacher" / "office_clerk" / "delivery_rider" / "retiree" | yes |  |
| `budget_inr` | integer | yes | ≥10.0; ≤150.0 |
| `price_sensitivity` | "low" / "medium" / "high" | yes |  |
| `hunger_level` | integer | yes | ≥1.0; ≤5.0 |
| `time_pressure` | "low" / "medium" / "high" | yes |  |
| `decision_style` | "impulsive" / "deliberate" / "indecisive" | yes |  |
| `device` | "low_end_android" / "mid_android" / "iphone" / "desktop" | yes |  |
| `network` | "2g" / "3g" / "4g" / "wifi" | yes |  |
| `preferred_language` | "en" / "hi" | yes |  |
| `diet` | "veg" / "eggetarian" / "non_veg" | yes |  |
| `tea_preference` | "loves_chai" / "neutral" / "prefers_coffee" | yes |  |
| `visit_intent` | "just_browsing" / "maybe" / "ready_to_buy" | yes |  |
| `population` | "synthetic" / "human" | yes |  |
| `persona_version` | string | yes |  |

### `VariantInfo`

| Field | Type | Required | Notes |
|---|---|---|---|
| `value` | string | yes |  |
| `flagsmith_key` | string | yes |  |
| `role` | "control" / "treatment" | yes |  |
| `description` | string | yes |  |

### `VariantResultIn`

| Field | Type | Required | Notes |
|---|---|---|---|
| `exposures` | integer | yes | ≥0.0 |
| `conversions` | integer | yes | ≥0.0 |
| `conversion_rate` | number or null | no |  |
| `credible_interval` | [number, number] or null | no | [low, high] of the conversion rate, each 0–1 |

### `VariantStats`

| Field | Type | Required | Notes |
|---|---|---|---|
| `exposures` | integer | yes |  |
| `conversions` | integer | yes |  |
| `conversion_rate` | number or null | yes |  |
| `avg_cart_value_inr` | number or null | yes |  |
| `errors` | integer | yes |  |
| `excluded` | integer | yes |  |

### `WorldResponse`

| Field | Type | Required | Notes |
|---|---|---|---|
| `environment` | string | yes |  |
| `festival_banner` | BannerOut | yes |  |
| `menu_language_default` | string | yes |  |
| `updated_at` | string | yes |  |
