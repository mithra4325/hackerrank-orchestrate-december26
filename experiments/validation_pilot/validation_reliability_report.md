# Validation, Verification & Reliability Report

## 1. Existing Architecture Inspected

Before implementing the validation layer, the entire existing codebase in [code/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/main.py) and schemas in `dataset/` (`output_json.md`, `sample_output.csv`, `ad_limits.sqlite`, `case_scopes.sqlite`, `outcome_reports.sqlite`, `secondary_reports.sqlite`, `ab_tests.sqlite`, `video_segment_metrics.sqlite`) were audited:

- **Agent loop (`run_agent_loop`, lines 2425–2508):** Uses `google.genai.Client.chats.create(...)` with `temperature=0.0`, `response_mime_type="application/json"`, and `AutomaticFunctionCallingConfig(maximum_remote_calls=max_tool_calls)`.
- **Tools (`build_agent_tools`, lines 2057–2150):** 8 callable tools sharing read-only SQLite connections (`get_campaign_brief`, `get_scope_performance`, `get_ad_limits`, `get_creative_details`, `inspect_creative`, `get_ab_test_evidence`, `get_video_segment_evidence`, `get_peer_benchmarks`).
- **Response parser (`parse_agent_json_response`, lines 1002–1041):** Checks top-level JSON parsing and `_REQUIRED_AGENT_KEYS`, without checking nested schema types, numerical accuracy, capacity, secondary limits, or temporal/source-ID integrity.
- **Identified integration boundary:** Kept `code/main.py`, `dataset/`, `dataset/output.csv`, and all `code/ml/` & `code/evaluation/ml_*` files untouched; built the independent validation, reliability, and CSV checking package cleanly under `code/validation/`.

---

## 2. Files Added & Responsibilities

| File | Responsibility |
| :--- | :--- |
| [__init__.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/__init__.py) | Public exports for validators, reliability loop, and CSV checks |
| [ground_truth.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/ground_truth.py) | `build_case_verification_context()`, `CaseVerificationContext`, `PairGroundTruth`, `calculate_objective_value()` |
| [validators.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/validators.py) | `normalize_decision_payload()`, `validate_schema()`, `validate_budget()`, `validate_eligibility()`, `validate_and_correct_capacity()`, `validate_objective_and_secondary()`, `validate_evidence()`, `validate_agent_decision()` |
| [reliability.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/reliability.py) | `ToolBudgetState`, `build_tool_budget_aware_tools()`, `_resolve_model_chain()`, `run_validated_agent()` |
| [csv_validator.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/csv_validator.py) | `OUTPUT_CSV_COLUMNS`, `format_output_csv_row()`, `write_validated_output_csv()`, `validate_output_csv()` |
| [test_suite.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/test_suite.py) | Deterministic unit, negative, boundary, regression, CSV, integration, and failure-injection tests (`15` tests) |
| [run_all_verification.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/run_all_verification.py) | Full verification harness (unittest + gold 37 CSV + live Gemini sample sweep + repeated runs) |

*(Zero ML imports or dependencies anywhere inside `code/validation/`.)*

---

## 3. Validation Components & How Each Check Works

1. **Budget Validation (`validate_budget`):** Enforces `abs((sum(allocations) + unallocated_budget_usd) - requested_budget_usd) <= $0.000001`. Rejects negative allocations or negative unallocated budget and never silently alters allocations to force equality.
2. **Eligibility Validation (`validate_eligibility`):** Checks every positive allocation against the DB-derived `allowlist_pairs` (`eligible == 1`, `ad_source == 'campaign'`, verified delivery support) and `prohibited_pairs` (rejecting peer ads, `eligible == 0` scopes, unknown/wrong-campaign ads, zero-capacity caps, and duplicate `(ad, scope)` pairs).
3. **Capacity Validation & Automatic Unambiguous Correction (`validate_and_correct_capacity`):** Verifies `ad_max_spend_usd`, `scope_max_spend_usd`, `remaining_capacity` (`<= 0` enforces `effective_cap = 0.0`), and `effective_spend_cap_usd` using `effective_on <= as_of` and `reported_on <= as_of`.
   - **Automatic correction:** Trims *only* sole-ad positive cap overages where excess is non-material (`excess <= $10.00` or `<= 15%`), moving exact excess back to `unallocated_budget_usd` and re-running all subsequent validators (`budget`, `eligibility`, `secondary`, `objective`, `evidence`).
   - **Material changes / conflicts:** Multi-ad scope conflicts, `0`-cap violations, or large overages (`> $10` and `> 15%`) set `material_change_required = True` and trigger Gemini regeneration instead of guessing which ad to cut.
4. **Evidence Validation (`validate_evidence`):**
   - Verifies every `source_id` in `evidence_refs`, `evidence_based_findings`, `comparisons`, and `creative_recommendations` exists for the campaign/case and rejects post-`as_of` records (`future_source_ids`).
   - Checks client vs. peer separation (funded allocations must cite client evidence, not peer-only sources).
   - Verifies numerical claims (`spend_usd`, `qualifying_outcomes`) against DB ground truth and blocks reporting NULL/pending counts numerically or as `0`.
   - Checks rationale consistency (e.g., rejects rationales claiming `\$0` allocated when allocations total `> \$0`).
5. **Objective & Secondary Hard-Constraint Validation (`validate_objective_and_secondary`):**
   - Treats `secondary_metric` (`<=` / `>=` `secondary_limit_pct`) and confirmed outcome status as hard constraints on every funded pair (`pending`/`unavailable` secondaries cannot be funded or marked `meets_limit=true`).
   - Recalculates `cost_per_outcome`, `net_value` (`confirmed_outcomes * (outcome_value_usd - incentive_cost_usd) - spend_usd`), and `max_confirmed_outcomes` from verified SQLite sums; forbids numeric `cost_per_outcome` when `confirmed_outcomes == 0` or `pending`.
6. **JSON Schema & Normalisation (`normalize_decision_payload`, `validate_schema`):** Performs benign formatting normalisation (whitespace trimming, promoting flat `allocations[i].scope_id` to `scope.scope_id`) while validating all top-level keys, nested structures, enums (`PERMITTED_METRIC_STATUSES`, `PERMITTED_COMPARISON_STATUSES`), and `analyzed` vs. `proposed` `comparison_id` rules.
7. **Whole-File CSV Validation (`validate_output_csv`):** Checks exact column names/order (`OUTPUT_CSV_COLUMNS`), 1:1 `case_id` coverage (no missing, duplicate, or unexpected rows), valid JSON arrays across all 5 `_json` columns, positive/reconciled numeric values, and full per-row budget/constraint/evidence verification.

---

## 4. Session Preservation, Regeneration, Retries & Fallback Flow

- **Session history & regeneration (`run_validated_agent`):** Creates one persistent `chat = client.chats.create(...)` per model attempt. When `parse_agent_json_response()` or `validate_agent_decision()` fails, `report.build_regeneration_feedback(budget.remaining)` is appended as the next user message inside that **same `chat` session**, requesting a complete JSON regeneration (never a partial patch) and re-running the entire validation pipeline up to `max_regenerations` (`2`).
- **Tool-call budget tracking (`ToolBudgetState` + `build_tool_budget_aware_tools`):** Wraps all 8 existing tools without modifying their DB behavior, decrements remaining budget per tool call across initial + regeneration turns, embeds `_tool_budget: {"used", "remaining", "limit"}` in every tool return dictionary, updates `AutomaticFunctionCallingConfig(maximum_remote_calls=budget.remaining)` before every `chat.send_message(...)`, and reports remaining tool calls in validation feedback prompts.
- **API retries & fallback models (`_tracked_api` + `_resolve_model_chain`):** Retries transient `429` RPM/TPM and `503`/`504`/`500` server errors (`max_api_retries=2`, failing over immediately without waiting `90s` on `RequestsPerDay` daily exhaustion). Uses active configured fallback models (`3.5-flash-lite` -> `3.1-flash-lite`) with `60,000 ms` `HttpOptions` timeout, preserving identical system instructions, tools, and validators. If all retries, regenerations, and fallbacks exhaust, stops safely (`status="failed"`, `decision=None`, zero fabrication).

---

## 5. Verification Results & Implementation Status

| Verification Suite | Outcome | Observed Coverage & Exact Details |
| :--- | :---: | :--- |
| **Deterministic Unit, Boundary, Negative, CSV & Failure-Injection Tests (`test_suite.py`)** | **15 / 15 PASSED** | Ran after final code edits (`1.90s`). Covers budget exact/`±1e-6`, peer/ineligible rejection, minor cap trim vs material excess rejection, secondary hard limit + objective math (`cost_per_outcome`, `net_value`), fabricated & post-`as_of` evidence, missing/pending as `0`, malformed JSON/missing keys, `ToolBudgetState` limit enforcement, session regeneration integration, API retry + fallback switch, fallback exhaustion safe stop, empty-evidence safe unallocated handling, corrupted CSV checks, and existing `code/main.py` regression parity. |
| **Gold `sample_output.csv` Offline CSV Validation (`validate_output_csv`)** | **37 / 37 PASSED** | All `37` worked plans in [sample_output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/sample_output.csv) passed schema, budget reconciliation (`<= \$1e-6`), eligibility, capacity, secondary limits, objective math, and evidence verification (`0` failures). |
| **Live Gemini Sample Suite (`run_validated_agent`, stopped early at `16 / 37` per user)** | **12 / 16 PASSED** (`4` failed safely) | **`0 / 16` passed on Round 0 (`first_try_passed=0`)**, proving validation caught real Gemini errors before output: **12 / 16** (`case_01`–`case_07`, `case_09`–`case_11`, `case_14`–`case_15`) recovered and **PASSED** cleanly (`28` regenerations, `41` API retries, `14` fallback switches to `3.1-flash-lite`, `0` auto-corrections). Notably `case_04` caught & fixed `scope_69` multi-ad cap exceedance (`\$165>\$81`) + spend mismatch (`\$36!=\$68`), while `case_16` caught `\$105>\$75` cap exceedance, two `20%>10%` cancellation violations, and 3 spend mismatches before hitting empty-response/429 exhaustion. |
| **Passing Live CSV Output Check ([validation_sample_output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/validation_sample_output.csv))** | **12 / 12 PASSED** | Exported and independently re-verified via `write_validated_output_csv` (`valid=true`, `validated_rows=12`, `failed_rows_count=0`). |
| **Remaining Live Samples (`case_17`–`case_637`) & Repeated-Run Consistency Tests** | **NOT COMPLETED** | Stopped cleanly after `16` live runs per explicit user instruction (`"16 is enough stop"`) due to free-tier `250K TPM`, `503`/`504`, and `20 RPD` rate limits on the API key. Traces preserved at `code/evaluation/validation_sample_runs/` and results at [validation_reliability_results.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/validation_reliability_results.json). |

### Live Sample Failures Preserved (`4 / 16`, Stopped Safely Without Fabrication)
- `case_08`: Round 0 caught missing `comparison_id`; `3.1-flash-lite` hit `250K TPM` + empty response; `3.6-flash`/`3.5-flash` hit `504 DEADLINE_EXCEEDED`.
- `case_12`: `3.5-flash-lite` hit `503`, `3.1-flash-lite` hit empty responses + `250K TPM`, fallback hit `20 RPD` daily limit (`80,680s`).
- `case_13`: `3.5-flash-lite` hit `503` on Round 1; `3.1-flash-lite` hit empty response + `250K TPM` across Round 1–2.
- `case_16`: Round 0 on `3.5-flash-lite` caught 6 cap/secondary/numerical violations before `503`; fallback `3.1-flash-lite` hit `429` / empty responses on regeneration.

---

## 6. Regression Verification on Original Loop & Tools

- [code/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/main.py) retrieval (`get_marketing_request`, `retrieve_case_evidence`), 8-tool definitions (`build_agent_tools`), `parse_agent_json_response`, `evaluate_strategy_run`, `run_agent_loop`, all `dataset/*`, and all `code/ml/*` & ML experiment artifacts remain intact and passing (`test_regression_existing_agent_functions_untouched` passed).
