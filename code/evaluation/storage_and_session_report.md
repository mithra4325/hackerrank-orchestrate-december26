# Storage, Checkpoints & Session Management Report

## 1. Architecture Summary

Persistent storage, atomic checkpointing, session state tracking, and resumable batch execution are implemented cleanly in a single module, [code/storage.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/storage.py) (`CaseExecutionStore` and `run_production_workload`), integrated directly with session-preserving validation in [code/validation/reliability.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/reliability.py) (`run_validated_agent`) and [code/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/main.py) (`run_agent_loop`). No duplicate checkpoint stores exist.

Storage root (configurable via `--run-dir`): `code/runs/production/`:
- `cases/<case_id>.json`: Authoritative per-case execution, session, validation, and decision record.
- `checkpoint_state.json`: Atomic run-level index (`expected_case_ids`, `completed_case_ids`, `failed_case_ids`, `pending_case_ids`, `counts`, `token_totals`, `last_probe`, `updated_at`).
- `corrupted/`: Quarantine directory + `quarantine.log` isolating unreadable or schema-invalid JSON artifacts without crashing recovery.

---

## 2. Per-Case Persistent Record Contract

Every persisted `cases/<case_id>.json` stores all required operational fields:

| Field | Contents |
| :--- | :--- |
| `case_id` | Request identifier |
| `original_request` | Exact raw CSV / input request dictionary |
| `normalized_request` | Output of `parse_and_validate_request` (including `ambiguities`) |
| `context_strategy` | Production strategy (`"A"`) |
| `model` | Resolved Gemini model executed for final/last attempt |
| `initial_response` | Unparsed Round-0 raw model response text |
| `tool_calls` | Ordered sequence of tool invocations (`tool`, `args`, `has_error`) |
| `tool_results` | Ordered tool responses recorded by `build_agent_tools` (`result`) |
| `validation_results` | Final `ValidationReport` summary plus round-by-round `validation_history` |
| `validation_errors` | All accumulated validation/parse errors |
| `regeneration_attempts` | Count of in-session full-JSON regeneration rounds |
| `api_retries` | Recorded transient API retry events (`model`, `attempt`, `wait_seconds`, `error`) |
| `final_decision` | Validated normalized decision object (`null` unless `execution_status == "completed"`) |
| `failure_reason` | Explicit failure description (`null` when `completed`) |
| `execution_status` | `"pending"`, `"completed"`, or `"failed"` |
| `timestamps` | ISO-8601 `created_at`, `started_at`, `updated_at`, `completed_at` |
| `usage` | Turn count, multimodal call count, input/output/total tokens |
| `session_state` | `in_memory_session_active` (`false` on disk), `system_instruction_sha256`, `tool_budget`, `conversation_history` (`session_messages`, `raw_responses`), `model_switches`, `attempt_count`, `prior_attempts` |

---

## 3. Session Preservation & Post-Restart Reconstruction

- **Within one active attempt (`run_validated_agent` -> `run_agent_loop`):** A single Gemini `chat` session is created per model attempt (`chat = client.chats.create(...)` on Round 0). When `parse_agent_json_response()` or `validate_agent_decision()` fails, `report.build_regeneration_feedback(budget.remaining)` is appended as the next turn inside that same `chat` session (`chat=session_chat`), keeping original context, tool calls, tool responses, invalid responses, validation errors, regeneration instructions, and remaining tool-call budget (`ToolBudgetState`).
- **Across process restarts:** On disk, `session_state.in_memory_session_active` is explicitly `false`. On explicit retry (`retry_failed=True`), `CaseExecutionStore.build_restart_context_note(case_id)` builds a `POST-RESTART EXECUTION CONTEXT` addendum summarizing prior failed attempt history and injects it cleanly into the restarted session without pretending the previous in-memory SDK chat object still exists.

---

## 4. Checkpoint Invariants & Corruption Recovery

- **Atomic writes:** `_atomic_write_json` writes UTF-8 LF JSON to a sibling temporary file, calls `flush()` and `os.fsync()`, and atomically swaps via `os.replace()`.
- **Immediate persistence & monotonic completion safety:** `save_case_result()` flushes each case and updates `checkpoint_state.json` immediately on case finish. A failed attempt is strictly prohibited from overwriting an existing `"completed"` record with a non-null `final_decision`; any such blocked failure is appended to `superseded_failed_attempts`.
- **Corruption & mismatch repair:** `load_or_repair_checkpoint(expected_case_ids)` verifies JSON readability and `expected_case_ids` alignment. If corrupted or stale, `_quarantine_corrupted_file()` moves the corrupted artifact into `corrupted/` and `rebuild_checkpoint()` deterministically reconstructs counts and token totals from valid `cases/*.json` files.
- **Duplicate prevention & deterministic CSV reconstruction:** `get_run_queue()` deduplicates IDs and always excludes `completed_case_ids`. `reconstruct_output_csv()` re-validates persisted completed decisions against `CaseVerificationContext` (`allow_auto_correct=False`) before writing rows in `marketing_requests.csv` order, never padding failed or pending cases.

---

## 5. Offline Verification Coverage (`StorageAndResumabilityTests`)

Verified in [code/validation/test_suite.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/test_suite.py) (`23 / 23 OK` total suite):
- `test_atomic_storage_complete_fields_and_no_overwrite_valid_with_failure`: Verifies all 16+ required persisted fields, tool results storage, and protection of completed decisions against later failure overwrites.
- `test_resumable_runner_checkpoint_corruption_retry_failed_and_csv_export`: Simulates interrupted batch (`2 completed, 1 failed`), injects `{CORRUPT_JSON!!!` into `checkpoint_state.json`, verifies quarantine & rebuild, resumes with `retry_failed=True` (confirming only `case_02` runs with `POST-RESTART EXECUTION CONTEXT` and validated CSV export grows to `3`), and verifies repeated-run idempotency (`0` LLM calls).
- `test_probe_halt_on_503_and_daily_quota_exhaustion`: Verifies the 1-call probe halts batch execution cleanly on `503 UNAVAILABLE` (`transient_service_unavailable`) and `429 RequestsPerDay` (`quota_exhausted`), preserving `pending` state cleanly.
