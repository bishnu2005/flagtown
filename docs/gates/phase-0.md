# Gate 0 — Scaffold and gate machinery

```text
🚦 GATE 0 — Scaffold and gate machinery: PASS
Time: 2026-11-27 23:05 IST · Commit: 7a40706 (+ uncommitted changes)
Lint/format: ✅
Offline tests (phases 0–0): 116/116 ✅
Live checks: N.A. (no live checks in this phase)
Secret scan: ✅
Human checks: H1 The repo is visible on GitHub with the first commit pushed ✅ confirmed
Verdict: PASS → waiting for "proceed"
```

## Checks

| Group | Check | Result | Time | Detail |
|---|---|---|---|---|
| lint | `ruff check` | ✅ | 0.1 s | exit 0 |
| lint | `ruff format --check` | ✅ | 0.0 s | exit 0 |
| secrets | `secret scan (tree + history)` | ✅ | 0.3 s | ✅ secret scan: clean (tree: 186 files · history: 10 commits) |
| offline | `offline tests (phases 0–0)` | ✅ | 3.6 s | 116/116 |
| live | `live checks` | N.A. | 0.0 s | no live checks in this phase |

## Offline tests (116)

<details><summary>Every test in this run</summary>

- ✅ `phase0/test_config::test_env_example_inline_comments_read_as_blank`
- ✅ `phase0/test_config::test_config_loads_from_env_example_defaults`
- ✅ `phase0/test_config::test_every_setting_is_documented_in_env_example`
- ✅ `phase0/test_config::test_missing_required_key_gives_clear_error`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[API_HOST]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[API_PORT]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[APP_ENV]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[CORS_ORIGINS]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[DATABASE_URL]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[FLAGSMITH_EVENTS_MAX_BUFFER]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[FLAGSMITH_EXPERIMENT_FLAG]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[FLAGSMITH_FESTIVAL_FLAG]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[FLAGSMITH_LANGUAGE_FLAG]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[FLAGSMITH_METRIC_EVENT]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_BASE_URL]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_CONCURRENCY]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_DAILY_TOKEN_BUDGET]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_MAX_RPM]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_MAX_TOKENS]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_MAX_TPM]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_PROVIDER]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_TEMPERATURE]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[LLM_TIMEOUT_S]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[RUNS_DIR]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[SIM_DEFAULT_POPULATION]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[SIM_SEED]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[SIM_SPAWN_INTERVAL_MS]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[STALL_ENVIRONMENT]`
- ✅ `phase0/test_config::test_every_non_blank_example_key_is_required[WORLD_POLL_INTERVAL_S]`
- ✅ `phase0/test_config::test_no_env_file_lists_every_missing_key_and_the_fix`
- ✅ `phase0/test_config::test_invalid_value_names_the_key`
- ✅ `phase0/test_config::test_stall_page_can_never_point_at_production`
- ✅ `phase0/test_config::test_secrets_are_hidden_in_repr_and_dumps`
- ✅ `phase0/test_doctor::test_doctor_offline_passes_and_masks_keys`
- ✅ `phase0/test_doctor::test_doctor_explains_a_broken_config`
- ✅ `phase0/test_gate_tool::test_gates_yaml_covers_phases_0_to_9`
- ✅ `phase0/test_gate_tool::test_live_checks_are_required_where_part_c_says_so`
- ✅ `phase0/test_gate_tool::test_gate_refuses_skip_live_flag_when_live_checks_are_required`
- ✅ `phase0/test_gate_tool::test_gate_rejects_unknown_human_check_ids`
- ✅ `phase0/test_gate_tool::test_gate_rejects_unknown_phase`
- ✅ `phase0/test_health::test_health_returns_200_with_all_fields`
- ✅ `phase0/test_health::test_health_reports_configured_keys_without_leaking_them`
- ✅ `phase0/test_health::test_errors_use_the_b13_envelope`
- ✅ `phase0/test_make_dev::test_make_dev_starts_and_stops_cleanly`
- ✅ `phase0/test_repo_hygiene::test_env_file_is_git_ignored`
- ✅ `phase0/test_repo_hygiene::test_runtime_and_secret_files_are_git_ignored[.env.local]`
- ✅ `phase0/test_repo_hygiene::test_runtime_and_secret_files_are_git_ignored[runs/run_20261128-1200_dev_ABCD/events.jsonl]`
- ✅ `phase0/test_repo_hygiene::test_runtime_and_secret_files_are_git_ignored[data/flagtown.db]`
- ✅ `phase0/test_repo_hygiene::test_runtime_and_secret_files_are_git_ignored[data/flagtown.db-journal]`
- ✅ `phase0/test_repo_hygiene::test_runtime_and_secret_files_are_git_ignored[.gate_state/phase-0.json]`
- ✅ `phase0/test_repo_hygiene::test_files_meant_for_git_are_not_ignored[.env.example]`
- ✅ `phase0/test_repo_hygiene::test_files_meant_for_git_are_not_ignored[data/personas.v2.json]`
- ✅ `phase0/test_repo_hygiene::test_files_meant_for_git_are_not_ignored[samples/demo-run/events.jsonl]`
- ✅ `phase0/test_repo_hygiene::test_files_meant_for_git_are_not_ignored[docs/gates/phase-0.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[CLAUDE.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[PROGRESS.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[README.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[LICENSE]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[.env.example]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[.gitignore]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[.python-version]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[pyproject.toml]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[uv.lock]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[Makefile]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[prompts/README.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[scripts/gate.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[scripts/gates.yaml]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[scripts/secret_scan.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[scripts/hooks/pre-commit]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/DECISIONS.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/ARCHITECTURE.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/EXPERIMENT.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/RESULTS.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/API.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/MANUAL_SETUP.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/DEPLOY.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/AI_TOOLS.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/DEMO_SCRIPT.md]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/gates]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[docs/screenshots]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[data]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/main.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/config.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/logging.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/cli.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/api/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/api/health.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/core/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/core/errors.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/personas/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/flags/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/stall/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/agents/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/sim/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/mayor/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[backend/flagtown/store/__init__.py]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[tests/phase0]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[tests/fixtures]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[tests/golden]`
- ✅ `phase0/test_repo_hygiene::test_b6_layout_exists[frontend/README.md]`
- ✅ `phase0/test_repo_hygiene::test_license_is_mit`
- ✅ `phase0/test_repo_hygiene::test_python_version_is_pinned_to_312`
- ✅ `phase0/test_secret_scan::test_scanner_catches_planted_fake_key[admin_api_header]`
- ✅ `phase0/test_secret_scan::test_scanner_catches_planted_fake_key[env_assignment]`
- ✅ `phase0/test_secret_scan::test_scanner_catches_planted_fake_key[flagsmith_server_key]`
- ✅ `phase0/test_secret_scan::test_scanner_catches_planted_fake_key[groq_key]`
- ✅ `phase0/test_secret_scan::test_scanner_catches_planted_fake_key[openai_style_key]`
- ✅ `phase0/test_secret_scan::test_scanner_catches_planted_fake_key[private_key]`
- ✅ `phase0/test_secret_scan::test_scanner_catches_planted_fake_key[token_header]`
- ✅ `phase0/test_secret_scan::test_scanner_passes_clean_tree`
- ✅ `phase0/test_secret_scan::test_scanner_catches_a_key_left_in_history`
- ✅ `phase0/test_secret_scan::test_scanner_blocks_a_staged_env_file`
- ✅ `phase0/test_secret_scan::test_scanner_catches_a_staged_key`
- ✅ `phase0/test_secret_scan::test_this_repo_tree_and_history_are_clean`
- ✅ `phase0/test_secret_scan::test_pre_commit_hook_runs_the_scanner`

</details>

## Run info

- Command: `uv run python scripts/gate.py --phase 0 --confirm H1`
- Python 3.12.16 on Darwin arm64
- Written by scripts/gate.py; the gate never edits tests or sources.
