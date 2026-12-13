# Core Marketing Decision Agent — Finalisation Report

## 1. Existing Implementation Inspected

Inspected the existing core implementation, validation package, and prior case analysis before modifying code:

- [code/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/main.py): Request loaders, campaign brief parser, read-only SQLite retrieval across all 8 databases under `dataset/`, `retrieve_delivery_evidence`, `retrieve_case_evidence`, Gemini client/model selection (`select_free_tier_gemini_model`), `_AGENT_SYSTEM_INSTRUCTION`, `_OUTPUT_JSON_SCHEMA`, 8 `tool_*` functions + `build_agent_tools`, `build_approach_a_prompt`, `build_approach_b_prompt`, `run_agent_loop`, `analyze_case_with_strategy`, and `analyze_case_with_tools`.
- [code/validation/](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/__init__.py): Independent truth builder (`build_case_verification_context` in `ground_truth.py`), multi-layer constraints/objective/evidence validators (`validate_agent_decision` in `validators.py`), CSV validator (`csv_validator.py`), bounded session recovery wrapper (`run_validated_agent` in `reliability.py`), and `test_suite.py`.
- [code/evaluation/core_agent_case_analysis.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/core_agent_case_analysis.md): Prior offline case analysis identifying key gaps (`comparisons[0].comparison_id: null` with `status="analyzed"`, `primary.name` drift, `net_value` ratio confusion, historical spend anchoring, multi-ad scope cap summation, and duplicate `chat.send_message` handling between `code/main.py` and `code/validation/reliability.py`).

## 2. Components Reused

- Read-only SQLite layer in `code/main.py` (`dataset_connections`, `get_scopes_for_case`, `get_ads_for_campaign`, `get_deliveries`, `get_ad_limits`, `get_outcome_reports`, `get_secondary_reports`, `get_ab_tests`, `get_video_segment_metrics`, `get_peer_deliveries_and_scopes`).
- All 8 Gemini callable tools (`get_campaign_brief`, `get_scope_performance`, `get_ad_limits`, `get_creative_details`, `inspect_creative`, `get_ab_test_evidence`, `get_video_segment_evidence`, `get_peer_benchmarks`) via `build_agent_tools`.
- Shared `run_agent_loop`, Gemini client/retry helpers (`create_gemini_client`, `select_free_tier_gemini_model`, `_call_with_rate_limit_retry`), `_OUTPUT_JSON_SCHEMA`, and `parse_agent_json_response`.
- Independent Python verification & recovery package in `code/validation/` (`build_case_verification_context`, `validate_agent_decision`, `ToolBudgetState`, `build_tool_budget_aware_tools`, `run_validated_agent`, `validate_output_csv`) without introducing any deterministic allocation optimizer.

## 3. Components Modified

### [code/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/main.py)
- Added `PERMITTED_OBJECTIVES`, `PERMITTED_SECONDARY_OPERATORS`, and `parse_and_validate_request(request_input, include_samples=True)` to deterministically parse `case_id`, JSON strings, `key=value` lines, or request dicts and reject missing/ambiguous fields without inventing values.
- Fixed `retrieve_delivery_evidence` so Approach A preloaded `ad_limits` enforce BOTH `reported_on <= as_of` AND `effective_on <= as_of` (while `tool_get_ad_limits` continues exposing `excluded_future_effective_count`).
- Added missing `temperature: float | None = None` parameter in `generate_gemini_response`.
- Strengthened `_AGENT_SYSTEM_INSTRUCTION` and `_OUTPUT_JSON_SCHEMA` to:
  - Enforce canonical `decision_metrics[].primary.name` (`cost_per_outcome`, `net_value`, or `max_confirmed_outcomes`).
  - Explicitly define `net_value = confirmed_outcomes * (outcome_value_usd - incentive_cost_usd) - spend_usd` (never ROI ratio).
  - Forbid `comparisons[].status == "analyzed"` with `comparison_id: null` (require real `ab_tests.comparison_id` or `status="proposed"`).
  - Require checking multi-ad scope cap sums against `scope.max_spend_usd`, scaling winning compliant ads up to verified caps without anchoring on historical spend, respecting settled secondary constraints, and keeping latest snapshots without double-counting.
- Updated `build_approach_a_prompt` to separate `campaign_ads` from `peer_ads_benchmarks_only`, include `peer_evidence_up_to_as_of` explicitly labeled as non-fundable benchmark evidence, and surface explicit `as_of`, NULL/pending, and `net_value` rules.
- Extended `run_agent_loop` to accept optional `chat`, `system_instruction`, `max_api_retries`, `retry_delay_seconds`, `return_chat`, and `api_retries_out`, plus safe handling when fake/test chat objects lack `get_history()` and disabling AFC when `max_tool_calls <= 0`.
- Updated `analyze_case_with_strategy` to invoke `parse_and_validate_request` and always return `raw_text`, and wired `analyze_case_with_tools(..., validate=True, max_regenerations=2)` directly through `validation.reliability.run_validated_agent` with `context_strategy="A"`.

### [code/validation/reliability.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/reliability.py)
- Eliminated duplicate chat/retry loop in `run_validated_agent` by delegating initial and regeneration session turns to `agent_main.run_agent_loop(..., chat=session_chat, return_chat=True)`.
- Added `parse_and_validate_request` validation at entry and preserved `raw_text` and full `recovery["raw_responses"]` across rounds for debugging on both pass and failure.

### [code/validation/test_suite.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/test_suite.py)
- Added `on_send_hook` forwarding on `_FakeGeminiClient` and 3 new tests (`test_request_parsing_valid_ambiguous_and_missing`, `test_approach_a_prompt_contents_temporal_limits_and_no_ml`, `test_analyze_case_with_tools_production_flow_schema_and_ml_isolation`).

## 4. ML Integration Confirmed Absent from Production

- Static scan across `code/main.py` and all production files in `code/validation/*.py` (excluding tests) returned **`0` ML imports or references** (`ml.predict`, `from ml`, `import ml`, `histgradient`, `randomforest`, `predict_outcome`).
- Verified during `test_analyze_case_with_tools_production_flow_schema_and_ml_isolation` that neither `ml` nor `ml.*` is loaded in `sys.modules` during `analyze_case_with_tools`.
- Preserved all files in `code/ml/` (`data_builder.py`, `features.py`, `train.py`, `evaluation.py`, `leakage_audit.py`, `predict.py`, `model/`) and historical ML reports under `code/evaluation/` completely untouched.

## 5. Final Production Execution Flow

1. **Receive & Parse Request (`parse_and_validate_request`)**: Deterministically normalizes `case_id`, JSON, `key=value`, or dict inputs; validates ISO dates, numeric fields, permitted objectives, and secondary operators; raises explicitly on missing or ambiguous fields.
2. **Retrieve Cutoff-Filtered Evidence (`retrieve_case_evidence`)**: Queries the 8 read-only SQLite DBs up to `as_of`, filtering preloaded `ad_limits` by both `reported_on <= as_of` and `effective_on <= as_of`, and isolating peer ads/deliveries from client ads.
3. **Construct Independent Truth Context (`build_case_verification_context`)**: Builds deterministic allowlist pairs, prohibited pairs, caps, settled secondary values, and objective expectations strictly for post-decision verification (never exposed to Gemini).
4. **Build Approach A Prompt (`build_approach_a_prompt`)**: Packages request, brief, eligible/ineligible scopes, separated `campaign_ads` and `peer_ads_benchmarks_only`, historical evidence (`deliveries`, `ad_limits`, `outcome_reports`, `secondary_reports`, `ab_tests`, `video_segment_metrics`, `peer_evidence_up_to_as_of`), tool descriptions, and `_OUTPUT_JSON_SCHEMA`.
5. **Run Gemini Session (`run_agent_loop`)**: Runs Gemini (with Approach A prompt + `_AGENT_SYSTEM_INSTRUCTION` + all 8 budget-tracked tools via `AutomaticFunctionCallingConfig`) to produce the allocation JSON.
6. **Parse & Independently Validate (`parse_agent_json_response` -> `validate_agent_decision`)**: Checks schema, budget reconciliation (`$0.000001` tolerance), eligibility allowlist/peer non-funding, capacities/scope sums (with minor unambiguous auto-correction only), temporal & numerical evidence fidelity, and primary/secondary math.
7. **Session-Preserving Recovery or Safe Failure**: On parse/validation failure, feeds exact error messages back into the same Gemini `chat` session via `run_agent_loop` up to `max_regenerations` (with API retries/fallback models bounded), preserving all `raw_responses`; fails safely (`status="failed"`, `decision=None`) if attempts are exhausted.

## 6. Initial Context Contents (Approach A)

Verified via inspection and unit tests on `case_01`, `case_02`, `case_04`, `case_09`, and `case_12`:
- `context_strategy`: `"APPROACH_A_FULL_INITIAL_CONTEXT"`
- `request` & `objectives_and_constraints` (primary objective, `success_event`, `outcome_value_usd`, `incentive_cost_usd`, secondary hard constraint, `budget_usd`, `as_of`, `decision_deadline`, explicit NULL/pending/`as_of`/peer/`net_value` rules)
- `campaign_brief`
- `eligible_scopes` & `ineligible_scopes`
- `campaign_ads` separated from `peer_ads_benchmarks_only`
- `initial_historical_evidence_up_to_as_of`: `deliveries`, `ad_limits` (`effective_on <= as_of` and `reported_on <= as_of`), `outcome_reports`, `secondary_reports`, `ab_tests`, `video_segment_metrics`, and `peer_evidence_up_to_as_of`
- `available_tools` (all 8 tools) & `required_json_schema`

## 7. Tool-Calling Behaviour

- All 8 tools remain registered on every Gemini session turn through `build_tool_budget_aware_tools`, enforcing a unified session cap (`max_tool_calls=16` default in production) and reporting `_tool_budget` (`used`, `remaining`, `limit`) after calls.
- When `remaining <= 0`, tool invocations return an explicit budget-exhausted JSON error and `run_agent_loop` disables further automatic tool calls (`AutomaticFunctionCallingConfig(disable=True)`).
- Multimodal creative calls (`inspect_creative`) cache per-ad observations and report multimodal token counts alongside agent turn tokens in `usage`.

## 8. Tests Executed and Results

All tests below were run **after the final edits** to `code/main.py`, `code/validation/reliability.py`, and `code/validation/test_suite.py`:

| Check | Scope | Outcome | Details |
|---|---|---|---|
| Syntax compile (`python -m py_compile`) | `code/main.py`, `code/storage.py`, `code/evaluation/main.py`, and `code/validation/*.py` (`10` files) | Passed (`exit 0`) | Zero syntax or bytecode issues |
| Complete validation & storage test suite (`python code/validation/test_suite.py`) | `23` unittest cases (unit, negative, boundary, CSV, integration, storage/checkpoints/corruption/resume, probe halt, 37-sample evaluator regression) | Passed (`23/23 ok` in `12.022s`) | Gemini API transport mocked via `_FakeGeminiClient` / `_SequentialFakeClient` with real SQLite DBs & validators |
| ML-in-production static scan | `9` non-test production files (`code/main.py`, `code/storage.py`, `code/evaluation/main.py`, `code/validation/*.py`) | Passed (`0` matches) | Confirmed zero production imports/calls to `code/ml/` |
| Offline 500-case & 5-case Approach A checks | All `500` scored cases (`marketing_requests.csv`) + `5` detailed sample cases | Passed (`500/500` offline audit; `5/5` sample checks) | `0` parse errors, `0` bundle errors, `0` context errors, `0` preloaded limit temporal violations |
| Live Gemini API probe & production batch (`python code/main.py`) | `models/gemini-3.5-flash-lite` + fallback chain over `500` scored cases (`code/runs/production/`) | Probe passed (`16` tok); `21 / 500` completed before daily quota halt | `22` attempted (`21` passed all evaluator checks & written to root `output.csv`; `1` failed `case_64` on `PerDay` 429 `limit=20`; `478` pending cleanly preserved) |
| Official evaluator (`python code/evaluation/main.py`) | `21` exported scored rows + `37` gold sample regression rows | `21/21` completed scored rows PASS; `37/37` sample regression PASS | Generated [evaluation.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/evaluation.md) and [usage_report.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/usage_report.md) |

## 9. Remaining Problems & Operational Notes

1. **Free-Tier daily Gemini quota exhausted after `22` production attempts (`21` completed):** On `case_64`, the Gemini API returned `429 RESOURCE_EXHAUSTED` (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, `limit: 20`, `retryDelay: 77424s`). Remaining `479` cases (`1` failed `case_64` + `478` pending) cannot finish until the daily quota resets or a higher-quota/paid `GEMINI_API_KEY` is configured in `.env`.
2. **Partial `output.csv` (`21 / 500` rows):** Root `output.csv` intentionally contains only the `21` verified completed cases cleanly ordered and validated (`479` uncompleted rows omitted rather than fabricated). Running `python code/main.py --retry-failed` followed by `python code/evaluation/main.py` resumes seamlessly from checkpoint without re-running any of the `21` completed cases.
