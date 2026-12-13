# Core Agent Case Analysis: Existing Approach A & Approach B Results (Zero-API Audit)

> **Scope & Restrictions:** Purely offline read-only analysis of existing repository artifacts (`0` Gemini API calls, `0` model reruns, `0` modifications to `code/main.py`, `dataset/`, `code/ml/`, or existing trace files). Ground truth in [sample_output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/sample_output.csv) and independent database verification via `code/validation/` are used strictly for post-hoc evaluation.

---

## 1. Executive Summary

Across three existing non-ML execution corpora in `code/evaluation/` (**`41` historical Gemini runs covering `22` distinct sample cases** out of `37` in `sample_marketing_requests.csv`):

1. **Overall Completion & Structural vs. Decision Quality:**
   - **Validated Approach A (`validation_sample_runs/`, `n = 16`, `case_01`–`case_16`):** **`0 / 16` passed on Round 0** unassisted, **`12 / 16` (`75.0%`) passed full schema, constraint, numerical, and evidence validation after regeneration/fallback**, and **`4 / 16` (`case_08`, `case_12`, `case_13`, `case_16`) failed safely** due to empty regeneration responses plus `503`/`504`/`429` exhaustion. Crucially, `"status": "passed"` did **not** guarantee optimal allocations: among the `12` structurally valid passes, **`7 / 12` (`58.3%`)** matched [sample_output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/sample_output.csv) identically (`L1 = \$0.00`), while **`5 / 12` (`41.7%`: `case_02`, `case_04`, `case_05`, `case_09`, `case_10`)** were fully compliant yet economically sub-optimal (`L1 = \$28–\$174`) because Gemini anchored on historical spend or picked a worse compliant CPO ad.
   - **Unvalidated Approach A (`context_strategy_traces/`, `n = 5`):** `5 / 5` parsed valid JSON, `2 / 5` matched ground truth identically (`L1 = \$52.60`, Jaccard `0.7333`), `0` tool calls (`14,811` tokens/case), though strict validation failed on `5 / 5` (mostly `comparisons` schema omissions plus wrong `net_value` ratio formula in `case_12` and a scope-cap breach `\$119 > \$77` in `case_02`).
   - **Unvalidated Approach B (`context_strategy_traces/` `n = 5` + `ml_ab_traces/*_run_A.json` `n = 15` = `20` runs across `19` cases):** Only **`11 / 20` (`55.0%`)** yielded parsed JSON (`5` HTTP `503 UNAVAILABLE`, `4` hit `max_tool_calls=16` with empty text), only **`4 / 20` (`20.0%`)** passed strict validation, only **`4 / 20` (`20.0%`)** matched ground truth, mean L1 was **`\$187.00`** (`\$108.55` on parsed runs), and avg tokens **`78,213`/run** (`5.3x` unvalidated Approach A's `14,811`).
2. **Context Strategy Conclusion:** Existing evidence is **sufficient to conclude that Approach A (Full Initial Context) substantially outperforms Approach B (Minimal Initial Context)** in completion reliability, allocation quality, hard-constraint safety, and token cost — **provided Approach A is paired with independent validation and regeneration** to catch scope-cap summation errors, numerical slips, and schema mismatches.
3. **Scored Pipeline Readiness:** `0 / 500` scored cases in [marketing_requests.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/marketing_requests.csv) have been run yet ([evaluation.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/evaluation.md) and [usage_report.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/usage_report.md) are `0` bytes; [dataset/output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/output.csv) is header-only). Remaining prompt, reasoning, and free-tier API quota risks must be resolved before any 500-case batch run.

---

## 2. Corpus Inventory Inspected

| Source File / Directory | Cases / Runs | Strategy & Configuration | Output Artifact |
| :--- | :---: | :--- | :--- |
| `code/evaluation/validation_sample_runs/case_01..16.json` | 16 cases (16 runs) | Approach A + `code/validation/` regeneration & fallback (stopped at 16 per user) | [validation_reliability_report.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/validation_reliability_report.md), [validation_reliability_results.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/validation_reliability_results.json), [validation_sample_output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/validation_sample_output.csv) |
| `code/evaluation/context_strategy_traces/case_*_approach_*.json` | 5 matched cases (10 runs) | Approach A vs. Approach B unvalidated paired run (`case_01, 02, 03, 12, 32`) | [context_strategy_comparison.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/context_strategy_comparison.md), [context_strategy_comparison.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/context_strategy_comparison.json) |
| `code/evaluation/ml_ab_traces/case_*_run_A.json` | 15 cases (15 runs) | Pure Approach B unvalidated, zero ML (`case_04..08, 11..14, 23, 27, 30..32, 35`) | [ml_gemini_ab_experiment.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_gemini_ab_experiment.md), [ml_ab_experiment_results.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_ab_experiment_results.json) |
| Machine-readable audit dump created this session | 41 runs (22 unique cases) | Independent re-audit via `build_case_verification_context()` + `validate_agent_decision()` + `sample_output.csv` | [core_agent_case_analysis.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/core_agent_case_analysis.json) |

*(Note: `ml_ab_traces/*_run_B.json` used ML suggestions and were analyzed separately in [ml_gemini_ab_experiment.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_gemini_ab_experiment.md); `0` ML runs are mixed into the core Approach A vs. Approach B tables below.)*

---

## 3. Case-by-Case Analysis Across All 22 Covered Cases (`41` Non-ML Runs)

### Part A: Validated Approach A Runs (`code/evaluation/validation_sample_runs/`, `n = 16`)

*Legend: `Regen/Ret/Sw` = regenerations / API retries / model switches; `Full Val` = independent schema + budget + eligibility + cap + secondary + objective + evidence verification; `L1` & `Jacc` = spend distance & pair Jaccard vs. [sample_output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/sample_output.csv).*

| Case (`Obj`, Budget) | Status (Regen / Ret / Sw) | Tools / Tokens | Round-0 Catch Summary | Final Validation | Final Alloc vs. GT (`L1` / `Jacc`) | Decision Quality & Reasoning Assessment |
| :--- | :---: | :---: | :--- | :---: | :---: | :--- |
| `case_01` (`cpo`, `\$180`) | **passed** (`1 / 0 / 0`) | `0` / `27,116` | `comparisons[0].held_fixed` not array | **PASS** | **EXACT GT** (`\$0` / `1.0`) | Funded `ad_13@scope_29=\$110`, `ad_12@scope_110=\$55`, unalloc `\$15`; correctly rejected `ad_13@scope_110` (`12%>10%`). |
| `case_02` (`cpo`, `\$171`) | **passed** (`1 / 0 / 0`) | `0` / `34,610` | `primary.name` used `cost_per_confirmed_eligible_kit_request` | **PASS** | **Sub-optimal** (`\$164` / `0.333`) | **Compliant but flawed:** Funded `ad_05@scope_54=\$52` (historical spend, vs `\$77` cap) + `ad_01@scope_40=\$62` (CPO `\$4.77`, `7.14%`), missing `ad_04@scope_40` (CPO **`\$3.95`**, `5.0%`). Left `\$57` unalloc vs GT `\$17`. |
| `case_03` (`max`, `\$185`) | **passed** (`1 / 1 / 0`) | `0` / `37,763` | `primary.name` used `net_fulfilled_featured_apple_unit` | **PASS** | **EXACT GT** (`\$0` / `1.0`) | Funded `ad_06@scope_76=\$73`, unalloc `\$112`; avoided secondary breaches & unsettled lines. |
| `case_04` (`cpo`, `\$165`) | **passed** (`1 / 1 / 0`) | `0` / `47,466` | `scope_69` cap `\$165>\$81` + wrong `spend_usd` (`36 != 68`) | **PASS** | **Sub-optimal** (`\$28` / `0.500`) | **Compliant but diluted:** Anchored `ad_16@scope_69` at `\$67` historical spend and spilled `\$14` into `ad_13@scope_69` (worse CPO `\$6.20` vs `ad_16`'s `\$3.94`) instead of `\$81` all on `ad_16`. |
| `case_05` (`cpo`, `\$182`) | **passed** (`2 / 0 / 0`) | `0` / `76,355` | `comparisons[0].comparison_id` null on `analyzed` | **PASS** | **Sub-optimal** (`\$174` / `0.333`) | **Compliant but wrong ad:** Funded `ad_23@scope_88=\$74` (optimal), but picked **`ad_18@scope_117=\$87` (CPO `\$4.00`) over `ad_21@scope_117` (CPO `\$2.41`, `4.35%`)** — `66%` worse CPO! |
| `case_06` (`cpo`, `\$160`) | **passed** (`1 / 2 / 1`) | `10` / `180,276` | `primary.name` drift; `3.5-flash-lite` 503 -> `3.1-flash-lite` | **PASS** | **EXACT GT** (`\$0` / `1.0`) | Funded `ad_27@scope_02=\$74`, `ad_27@scope_104=\$86`, unalloc `\$0`; rejected `ad_24` (`20%>7%`). |
| `case_07` (`cpo`, `\$200`) | **passed** (`2 / 2 / 0`) | `0` / `62,420` | `comparisons[0].comparison_id` null on `analyzed` | **PASS** | **EXACT GT** (`\$0` / `1.0`) | Funded `ad_31@scope_92=\$65`, `ad_28@scope_48=\$78`, unalloc `\$57`. |
| `case_08` (`cpo`, `\$131`) | **failed** (`2 / 5 / 3`) | `0` / `0` | `comparisons[0].comparison_id` null -> `503`/`429`/`504` | **FAIL** | No output (`\$262` / `0.0`) | API `503`/`250K TPM`/`504` exhaustion across `4` models (`3.5-flash` fallback hit `504`). |
| `case_09` (`cpo`, `\$200`) | **passed** (`2 / 2 / 1`) | `16` / `203,612` | `comparisons[0].comparison_id` null -> `3.1-flash-lite` | **PASS** | **Sub-optimal** (`\$163` / `0.333`) | **Compliant but anchored/wrong pair:** Funded historical spend `\$59`/`\$58` on `ad_38@scope_118` (`cap=\$98`) & `ad_38@scope_90` (`\$4.46` CPO) instead of `ad_38@scope_118=\$98` & `ad_40@scope_90=\$66` (`\$4.29` CPO). |
| `case_10` (`cpo`, `\$177`) | **passed** (`3 / 3 / 1`) | `15` / `218,729` | `comparisons[0].comparison_id` null -> `3.1-flash-lite` | **PASS** | **Under-alloc** (`\$49` / `1.0`) | Identified exact right pairs (`ad_41@scope_36`, `ad_41@scope_42`), but anchored at `\$64`/`\$64` (unalloc `\$49`) instead of `\$74`/`\$103` (`\$0` unalloc). |
| `case_11` (`cpo`, `\$200`) | **passed** (`1 / 6 / 1`) | `16` / `326,411` | `comparisons[0].comparison_id` null -> `3.1-flash-lite` | **PASS** | **EXACT GT** (`\$0` / `1.0`) | Funded `ad_47@scope_17=\$78`, `ad_48@scope_96=\$66`, unalloc `\$56`. |
| `case_12` (`net`, `\$125`) | **failed** (`2 / 6 / 3`) | `0` / `0` | `comparisons[0].comparison_id` null -> `503`/`429 RPD` | **FAIL** | No output (`\$250` / `0.0`) | Failed safely after `3.5-flash-lite` `503`, `3.1-flash-lite` empty regens, `3.6-flash` `20 RPD`. |
| `case_13` (`cpo`, `\$200`) | **failed** (`3 / 4 / 1`) | `0` / `0` | `comparisons[0].comparison_id` null -> empty regens | **FAIL** | No output (`\$400` / `0.0`) | `3.5-flash-lite` `503`; `3.1-flash-lite` empty response after Round 0. |
| `case_14` (`cpo`, `\$160`) | **passed** (`2 / 2 / 1`) | `6` / `105,300` | `comparisons[0].comparison_id` null -> `3.1-flash-lite` | **PASS** | **EXACT GT** (`\$0` / `1.0`) | Funded `ad_59@scope_57=\$69`, `ad_60@scope_14=\$88`, unalloc `\$3`. |
| `case_15` (`cpo`, `\$171`) | **passed** (`2 / 3 / 1`) | `15` / `343,403` | Empty Round 0 -> `3.1-flash-lite` regenerated | **PASS** | **EXACT GT** (`\$0` / `1.0`) | Funded `ad_63@scope_99=\$70`, unalloc `\$101`. |
| `case_16` (`cpo`, `\$200`) | **failed** (`2 / 4 / 1`) | `0` / `0` | Cap `\$105>\$75` + two `20%>10%` secondary breaches + 3 spend errors | **FAIL** | No output (`\$400` / `0.0`) | Validation properly blocked severe multi-constraint & numerical hallucination; fallback returned empty. |

### Part B: Unvalidated `context_strategy_traces` (`n = 5` Paired A vs. B = `10` Runs)

| Case | Strategy A (Unvalidated Full Context) | Strategy B (Unvalidated Minimal Context) |
| :--- | :--- | :--- |
| `case_01` | **EXACT GT** (`\$0` L1, `J=1.0`, `0` tools, `11,742` tok); **FAIL** strict schema only (`comparisons[1].decision_rule` missing). | Compliant (`\$145` L1, `J=0.5`, `12` tools, `99,044` tok); **PASS** strict validation, but underfunded `ad_13@scope_29=\$20` (`\$160` unalloc), missed `ad_12@scope_110`. |
| `case_02` | `\$71` L1 (`J=0.667`, `0` tools, `17,658` tok); **FAIL** scope cap (`scope_40: \$119>\$77`) + `comparison_id` null. Funded `ad_04` & `ad_01` together over cap. | `\$325` L1 (`J=0.0`, `0` tools, `4,756` tok); **13 violations** — funded ineligible `scope_35`, `0` cap, fabricated metrics & `'get_scope_performance'` IDs. |
| `case_03` | `\$146` L1 (`J=0.0`, `0` tools, `16,508` tok); **FAIL** unconfirmed/no-delivery `ad_145@scope_76=\$73` + `comparison_id` null. | Parse failure (`16` tools exhausted, `210,547` tok, `0` JSON output). |
| `case_12` | `\$46` L1 (`J=1.0`, `0` tools, `19,261` tok); right pair, **FAIL** `net_value` formula (`4.7` / `5.39` ratios instead of `\$343` / `\$329` net value!). | `\$28` L1 (`J=1.0`, `12` tools, `147,395` tok); **FAIL** wrong `ad_53@scope_46` spend (`64 != 73`) & `net_value` (`352 != 343`). |
| `case_32` | **EXACT GT** (`\$0` L1, `J=1.0`, `0` tools, `8,887` tok); **FAIL** strict schema only (`evidence_refs[6].detail` empty string). | **EXACT GT** (`\$0` L1, `J=1.0`, `9` tools, `72,139` tok); **PASS** all checks. |

### Part C: Unvalidated Approach B in `ml_ab_traces/*_run_A.json` (`n = 15`, Zero ML)

| Case | Outcome & Validation (`Strat B`, No ML) | Tools / Tokens | L1 / Jacc | Key Findings / Failure Mode |
| :--- | :--- | :---: | :---: | :--- |
| `case_04` | **FAIL** parse error (`max_tool_calls=16`) | `16` / `181,918` | `\$330` / `0.0` | Exhausted all 16 tool calls returning empty text. |
| `case_05` | **PASS** strict validation (`\$0` allocated) | `0` / `4,235` | `\$161` / `0.0` | Skipped tools completely; safe `\$182` unallocated, missed `ad_21`, `ad_23`. |
| `case_06` | Allocation **EXACT GT**, **FAIL** strict validation | `13` / `156,961` | `\$0` / `1.0` | Found right allocation, emitted `comparisons[0].comparison_id: null`. |
| `case_07` | **FAIL** API `503 UNAVAILABLE` | `0` / `0` | `\$400` / `0.0` | Server error. |
| `case_08` | Allocation **EXACT GT**, **FAIL** strict validation | `15` / `226,800` | `\$0` / `1.0` | Found `ad_36@scope_119=\$82`, emitted `comparisons[0].comparison_id: null`. |
| `case_11` | **FAIL** parse error (`max_tool_calls=16`) | `16` / `181,195` | `\$400` / `0.0` | Exhausted 16 tool calls returning empty text. |
| `case_12` | **FAIL** parse error (`max_tool_calls=16`) | `16` / `183,141` | `\$250` / `0.0` | Exhausted 16 tool calls returning empty text. |
| `case_13` | Allocation **EXACT GT** (`\$0`), **FAIL** evidence | `0` / `4,806` | `\$0` / `1.0` | Skipped tools; cited fabricated `scope_105_perf`, `scope_112_perf`. |
| `case_14` | **FAIL** eligibility & evidence | `0` / `5,056` | `\$317` / `0.0` | Skipped tools; funded wrong-campaign `ad_15@scope_108=\$160`, cited `scope_108_performance`. |
| `case_23` | **FAIL** API `503 UNAVAILABLE` | `0` / `0` | `\$274` / `0.0` | Server error. |
| `case_27` | **PASS** strict validation (`J=1.0`, underfunded) | `19` / `81,307` | `\$66` / `1.0` | Funded `ad_124@scope_26=\$52`, `ad_123@scope_07=\$52` (GT `\$84`/`\$86`). |
| `case_30` | **FAIL** evidence (`\$0` allocated) | `0` / `4,964` | `\$152` / `0.0` | Skipped tools; cited fabricated `get_scope_performance_scope_03`, `get_ad_limits_scope_03_ad_01`. |
| `case_31`, `32`, `35` | **FAIL** API `503 UNAVAILABLE` (`3` cases) | `0` / `0` | `\$302`, `\$80`, `\$140` | Server errors. |

---

## 4. Approach A vs. Approach B Comparison

| Metric | Context Strategy `A` Unvalidated (`n=5`) | Validation Suite `A + Val` (`n=16`) | Context Strategy `B` Unvalidated (`n=5`) | All Non-ML `B` Combined (`n=20`) |
| :--- | ---: | ---: | ---: | ---: |
| Valid JSON completions | **5 / 5 (100%)** | 12 / 16 (75.0%) | 4 / 5 (80.0%) | 11 / 20 (55.0%) |
| Full strict validation pass (`full_val_ok`) | 0 / 5 (3/5 alloc-safe) | **12 / 16 (75.0%)** | 2 / 5 (40.0%) | 4 / 20 (20.0%) |
| Budget reconciled (`\$1e-6`) | 1 / 5 (schema blocker)\* | **12 / 16 (75.0%)** | 4 / 5 (80.0%) | 9 / 20 (45.0%) |
| Eligibility & cap pass (incl. parsed) | 3 / 5 allocations safe | **12 / 16 (100% of parsed)** | 3 / 5 | 7 / 20 (elig), 8 / 20 (cap) |
| Evidence & numerical verification pass | 1 / 5\* | **12 / 16 (75.0%)** | 2 / 5 | 4 / 20 (20.0%) |
| **Exact ground-truth allocation match** | **2 / 5 (40.0%)** | **7 / 16 (43.8%, 7/12 parsed)** | 1 / 5 (20.0%) | 4 / 20 (20.0%) |
| Mean L1 error vs. GT (`all` / `parsed`) | **\$52.60** / \$52.60 | \$118.12 / **\$48.17** | \$173.60 / \$124.50 | \$187.00 / \$108.55 |
| Mean pair Jaccard (`all` / `parsed`) | **0.7333** / 0.7333 | 0.5937 / **0.7917** | 0.5000 / 0.6250 | 0.3250 / 0.5909 |
| Avg tool calls / case | **0.00** | 4.88 (`0` on `3.5-fl`, `6–16` on `3.1-fl`) | 9.80 | 7.20 (`0` on `7`, `16+` on `4`) |
| Avg total tokens / case | **14,811** | 103,966 (inflated by regens & `3.1-fl`) | 106,776 | 78,213 |
| API / Max-Tool-Call failures | **0 / 5** | 4 / 16 (`503`/`504`/`429` empty) | 1 / 5 (`16` tools) | **9 / 20** (`5` API `503`, `4` tool cap) |

*\*Note: In `audit_decision()`, early `schema_errors` short-circuit individual boolean sub-flags in summary counts, so `case_01`/`32` Approach A had valid budget/eligibility/caps/evidence despite a single missing string in `comparisons`/`evidence_refs`.*

**Is the evidence sufficient?** **Yes for comparing Approach A vs. Approach B on sample cases (`13` overlapping cases covered by both strategies, including `5` exact same-condition pairs and `41` total runs).** However, direct parity must note two caveats: (1) `validation_16` had validation-regeneration + `3.1-flash-lite` fallback while `Approach B (n=20)` ran unvalidated, and (2) `ml_ab_traces` Run A occurred during heavier `503` server congestion (`5 / 15` failed API calls). Even restricting strictly to the controlled `context_strategy_traces` (`n=5`) and parsed-only subsets, **Approach A wins decisively on accuracy, safety, reliability, and cost (`7.2x` fewer tokens unvalidated)**.

---

## 5. Recurring Failure Patterns (Verified vs. Suspected Causes)

1. **Prompt & Schema Design Problems (Verified):**
   - `_OUTPUT_JSON_SCHEMA` (`"comparison_id": "string or null (MUST be null when status == proposed)"`) misleads Gemini into emitting `status: "analyzed", comparison_id: null` whenever it compares ads without a formal `ab_tests` row (`9 / 16` Round-0 failures in `validation_sample_runs`, plus `case_02`, `03`, `06`, `08`).
   - Descriptive vs. canonical objective naming: Request uses `cost_per_outcome`/`net_value`/`max_confirmed_outcomes`, while brief markdown uses domain phrasing, causing Round-0 `primary.name` mismatches (`case_02`, `03`, `06`) and `net_value` ratio confusion (`case_12` Strat A reported ROI ratio `4.7` instead of dollar net value `\$343.0`).
2. **Context & Tool-Retrieval Problems (Verified):**
   - **Approach B bipolar breakdown:** Gemini either skips tools (`tools = 0` on `7 / 20` runs) and hallucinates IDs/ads (`case_02` Strat B `scope_35`, `case_14` `ad_15@scope_108`, `case_13` `scope_105_perf`), OR loops one scope/ad at a time through `get_ad_limits` & `get_creative_details` until hitting `max_tool_calls = 16` and returning empty text (`4 / 20` runs: `case_03, 04, 11, 12`).
   - **Missing bulk scope tool (Verified):** Approach B provides only `scope_ids`, lacking a single-call campaign overview tool, guaranteeing high turn count (~10–17 turns) and multi-turn `503` exposure.
3. **Gemini Reasoning Problems (Verified):**
   - **Historical-spend anchoring (`case_02, 04, 09, 10`):** Funding past `spend_usd` (`\$52`, `\$67`, `\$59`, `\$64`) instead of scaling up to verified `max_spend_usd` (`\$77`, `\$81`, `\$98`, `\$103`).
   - **Sub-optimal primary selection (`case_02, 05, 09`):** Ignoring lower-CPO compliant ads (`ad_04` over `ad_01`, `ad_21` over `ad_18`, `ad_40` over `ad_38`).
   - **Multi-ad scope-cap summation slips (`case_02` `\$119>\$77`, `case_04` `\$165>\$81`, `case_16` `\$105>\$75`):** Violated `scope.max_spend_usd` when splitting across multiple ads in one scope.
4. **Output-Format & Model Behavior Problems (Verified):**
   - `gemini-3.1-flash-lite` frequently returned **empty `response.text`** after validation feedback / tool calls (`case_08`, `13`, `15`, `16`), consuming retries.
   - `response_mime_type="application/json"` with `tools` triggers SDK non-text `function_call` warnings when the AFC loop terminates cleanly at `max_tool_calls`.
5. **Validation-System Tradeoffs (Verified & Suspected):**
   - **Verified:** Caught `100%` of Round-0 violations (`case_04` multi-ad cap + wrong spend, `case_16` 6 violations, `case_12` wrong `net_value`), driving valid pass rate from `0/5` (unval A) to `12/16` (val A).
   - **Suspected side-effect:** Strict `comparisons` & `primary.name` validation errors forced extra regeneration turns on `case_01`–`15`, amplifying exposure to `250K TPM` (`429`) and `503` quota limits without improving allocation math when only the comparison label differed.

---

## 6. Representative Good & Bad Decisions

- **Best Decisions:**
  - `case_06` Validated Approach A (`ad_27@scope_02=\$74, ad_27@scope_104=\$86`, `\$0` unalloc): Correctly identified `ad_24` `20%` cancellation breach, funded `ad_27` to both scope caps (`L1=\$0.00`, `Jaccard=1.0`).
  - `case_01` Validated Approach A (`ad_13@scope_29=\$110, ad_12@scope_110=\$55`, `\$15` unalloc): Used Boston A/B test to reject `ad_13@scope_110` (`12%>10%`) and matched ground truth identically (`L1=\$0.00`).
  - `case_04` Validated Regeneration Save: Round 0 illegally spent `\$165` inside `scope_69` (`max=\$81`); validation feedback forced regeneration down to `\$81` compliant spend.
- **Worst Decisions:**
  - `case_02` Unvalidated Approach B (`ad_01@scope_35=\$171`): `0` tool calls, funded ineligible `scope_35` (`0` cap), invented CPO `11.4` (DB `3.24`), fabricated `get_scope_performance` IDs (`L1=\$325`).
  - `case_16` Round 0 Approach A (caught & blocked): Violated `scope_93` cap (`\$105>\$75`), funded two `20%>10%` cancellation violators, misreported 3 spend amounts (`75!=67`, `89!=59`, `30!=58`).
  - `case_05` Validated Approach A (`ad_18@scope_117=\$87` instead of `ad_21=\$87`): Structurally valid, but paid `\$4.00/outcome` instead of `\$2.41/outcome` (`L1=\$174`).

---

## 7. Strategy Verdict & Risks Before 500-Case Submission

- **Winning Strategy:** **Approach A (Full Initial Context) + Independent Validation Layer.** Preloading cutoff-filtered evidence cuts tokens by `~5x–7x`, avoids Approach B's `max_tool_calls=16` hang and `0`-tool hallucinations, and achieves higher exact GT accuracy (`43.8%` vs. `20.0%` overall; `58.3%` of validated passes).
- **Critical Pre-Submission Risks:**
  1. **API Quota & Transient Failures (`503` / `250K TPM` / `20 RPD`):** `4 / 16` validated Approach A cases failed exhaustion. A 500-case submission run requires paid-tier quota or paced concurrency + `gemini-3.5-flash-lite` single-turn Approach A without unnecessary regeneration triggers.
  2. **Prompt Fix Needed for Reasoning Quality (`case_02, 04, 05, 09, 10`):** Add explicit prompt instructions: (a) never anchor allocations to historical `spend_usd` when verified scope/ad caps allow scaling winning ads, (b) explicitly compare all compliant ads by primary metric (`min CPO`, `max net_value`, `max outcomes`) before selecting, and (c) use `comparisons` `status='analyzed'` *only* for recorded `ab_tests` IDs (else `status='proposed'` or `[]`) and canonical `objective` names in `decision_metrics`.
  3. **Approach A Preload Alignment:** Ensure `retrieve_case_evidence()` filters `ad_limits` by `effective_on <= as_of` as well as `reported_on <= as_of` so Round-0 preloaded limits never include future-effective caps.
  4. **Required Deliverables Still Empty:** `dataset/output.csv` (`500` scored cases), `code/evaluation/evaluation.md` (`500` verdicts), and `code/evaluation/usage_report.md` remain unpopulated until quota allows the full scored run.
