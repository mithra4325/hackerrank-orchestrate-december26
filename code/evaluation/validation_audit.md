# Independent Validation & Evaluator Audit Report

## 1. Validation & Evaluator Modules

The deterministic verification layer and official evaluator run strictly independently of Gemini (`0` ML imports or dependencies anywhere across [code/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/main.py), [code/storage.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/storage.py), [code/evaluation/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/main.py), or [code/validation/](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/__init__.py)):

| Component | Module | Responsibility |
| :--- | :--- | :--- |
| Independent DB Truth Builder | [ground_truth.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/ground_truth.py) | Builds `CaseVerificationContext` up to `as_of` across all 8 read-only SQLite DBs: client vs peer ad IDs, scope caps, DB eligibility allowlist & prohibited pairs, latest outcome snapshots, settled secondaries, effective & reported `ad_limits`, valid/future `source_id` sets, and A/B comparisons. |
| Constraint, Evidence & Schema Validators | [validators.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/validators.py) | `normalize_decision_payload`, `validate_schema`, `validate_budget`, `validate_eligibility`, `validate_and_correct_capacity`, `validate_objective_and_secondary`, `validate_evidence`, `validate_agent_decision`. |
| CSV Validator | [csv_validator.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/csv_validator.py) | `OUTPUT_CSV_COLUMNS` exact header check, 1:1 row coverage, JSON cell validation, and full per-row `validate_agent_decision` re-check. |
| Session Recovery Wrapper | [reliability.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/validation/reliability.py) | Bounded session regeneration via shared `agent_main.run_agent_loop`, tool budget tracking (`ToolBudgetState`), transient API retry + fallback chain, safe exhaustion failure. |
| Official Evaluator | [code/evaluation/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/main.py) | Audits both the 500-case production run (`output.csv` + checkpoints) and 37-sample regression dataset; writes `evaluation.md` and `usage_report.md`. |

---

## 2. Validator Guarantees & Defect Fixed During Audit

### Fixed Defect in `validate_schema`
- **Issue found:** In `code/validation/validators.py` lines 204–208, `"allocations"` validation assigned `allocs = decision["allocations"]` conditionally inside `if "allocations" in decision:`, then checked `if not isinstance(allocs, list):` unconditionally at outer indentation and still ran `for idx, item in enumerate(allocs):` without an `else:` branch — causing `UnboundLocalError` if `"allocations"` was missing or `TypeError` if `allocations` was `None`.
- **Fix applied:** Properly scoped `if not isinstance(allocs, list): errors.append(...) else: for ...`, covered by `test_negative_and_boundary_extensions`.

### Enforced Mathematical & Semantic Rules
1. **Budget (`validate_budget`):** Enforces `abs((sum(allocations) + unallocated_budget_usd) - budget_usd) <= $0.000001`, rejects negative allocations or negative unallocated amounts, and requires complete Gemini regeneration on failure.
2. **Eligibility (`validate_eligibility`):** Requires `(ad_variant_id, scope_id)` in DB `allowlist_pairs`; explicitly rejects peer ads (`ad_source == "peer"`), `eligible == 0` scopes, wrong-campaign ads, duplicate pairs, and prohibited combinations.
3. **Capacity (`validate_and_correct_capacity`):** Enforces `ad_max_spend_usd`, `scope_max_spend_usd`, `remaining_capacity`, multi-ad summed spend per scope, and effective limits filtered by `effective_on <= as_of` AND `reported_on <= as_of`. Auto-corrects only small unambiguous sole-ad positive cap overages (`<= $10` or `<= 15%`), moving excess cleanly into `unallocated_budget_usd` and re-running all checks; material or multi-ad conflicts trigger session regeneration (`material_change_required=True`).
4. **Evidence (`validate_evidence`):** Rejects post-`as_of` IDs (`future_source_ids`), unverified `source_id` references, fake `analyzed` comparisons (`comparison_id: null`), peer-only citations for funded placements, spend/outcome mismatches (`±$0.05` / `±0.01`), numeric `qualifying_outcomes` when `outcome_status != "confirmed"`, and contradictory `$0` rationales.
5. **Objective & Secondary Hard Constraints (`validate_objective_and_secondary`):** Treats secondary constraints (`<=` / `>=`) as hard blockers; rejects unsettled/unavailable secondary metrics on funded pairs; enforces `cost_per_outcome`, `max_confirmed_outcomes`, and `net_value = confirmed_outcomes * (outcome_value_usd - incentive_cost_usd) - spend_usd`; rejects numeric CPO when `confirmed_outcomes <= 0` or pending.

---

## 3. Offline Test Results (`23 / 23 PASSED`)

Executed `python -m py_compile` (all 10 Python files) and `python code/validation/test_suite.py` (`Ran 23 tests in 12.022s — OK`), covering:
- **Unit tests:** Request parsing/ambiguity tracking, Approach A prompt/temporal cutoff, eligibility, capacity, budget reconciliation, objective math, evidence/comparison validation, schema, CSV formatting, atomic storage, official 37-sample evaluator.
- **Integration tests:** Mocked full agent flow with tool invocation (`get_campaign_brief`), session-preserving validation regeneration, persistent multi-case storage, checkpoint rebuild, explicit `retry_failed` restart recovery, and zero-ML import verification.
- **Negative & boundary tests:** Peer funding, ineligible/unknown scope, negative allocation (`-1.0`), missing `allocations` key, exact `$0.000001` boundary vs over-tolerance, zero remaining capacity (`effective_spend_cap_usd=0.0`), zero/pending outcomes as `0` or numeric CPO, exact `as_of` cutoff date boundary, fabricated/future source IDs, invalid comparison IDs.
- **Reliability tests:** HTTP `503 UNAVAILABLE` probe halt & session retry, `429 PerDay` quota distinction, network timeout (`DeadlineExceeded`) fallback & safe exhaustion stop, corrupted `checkpoint_state.json` quarantine & repair, tool-call cutoff (`ToolBudgetState`), repeated execution idempotency (`0` duplicate calls).

---

## 4. Offline 500-Case Dataset & 37-Sample Evaluator Baseline Audit

- **All 500 scored requests (`dataset/marketing_requests.csv`):** Verified deterministically offline: `500/500` parsed via `parse_and_validate_request`, `500/500` generated Approach A bundles/prompts and `CaseVerificationContext` truth objects cleanly (`0` parse errors, `0` bundle errors, `0` context errors, `0` preloaded limit temporal violations, `0` empty-evidence cases).
- **37 worked sample cases (`dataset/sample_output.csv` evaluated by [code/evaluation/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/main.py)):**
  - `csv_structural_valid = True`
  - `schema_valid_count = 37 / 37`
  - `constraints_valid_count = 37 / 37`
  - `evidence_valid_count = 37 / 37`
  - `objective_valid_count = 37 / 37`
  - `overall_pass_count = 37 / 37`
  - `exact_gt_agreement_count = 37 / 37` (`mean_allocation_l1_usd = 0.0`)

---

## 5. Known Validation Limitations

1. **Request-text `net_value` terms (`16` scored requests with blank `outcome_value_usd`):** When `outcome_value_usd` is blank in `marketing_requests.csv` (because per-ad signed contribution terms appear in `request.question` or `ad_limits.reason`, as in `case_36`, `case_44`, `case_59`), `CaseVerificationContext` intentionally keeps `primary_metric_status="unavailable"` and `primary_metric_value=None` instead of applying fragile prose regexes. Secondary constraints, eligibility, budgets, capacities, and source IDs remain strictly validated, while exact per-ad contribution arithmetic in those cases relies on Gemini's adherence to `_AGENT_SYSTEM_INSTRUCTION` rather than hardcoded prose extraction.
2. **Qualitative rationale / strategic optimality:** Python validators verify constraint compliance, factual numerical accuracy, and source grounding without acting as a deterministic budget optimizer; optimal budget sizing within compliant bounds remains Gemini's strategic responsibility.
