# Controlled A/B Experiment: Gemini Approach B vs. Gemini Approach B + Frozen HGB Suggestions

## 1. Executive Verdict: **REMOVE ML**

Providing advisory `HistGradientBoosting` (`hgb_d6_lr05`, `A_no_date`) held-out test predictions inside Approach B prompts caused **unacceptable hard-constraint regressions and evidence-retrieval collapse**, worsening allocation decision quality overall:

- **Hard-constraint pass rate (completed valid JSON runs):** Run A passed **`6 / 7` (`85.7%`)** vs. Run B passing only **`5 / 14` (`35.7%`)** — a `-50.0` percentage-point drop (`9 / 14` Run B runs violated effective ad caps, scope caps, ineligible scopes, or pending/violating secondary limits). Crucially, **`0 / 9` funded (`>\$0`) Run B decisions passed hard constraints** (all `5` compliant Run B runs allocated `\$0`).
- **Tool-discovery collapse & hallucinated metrics/citations:** Despite explicit instructions to treat predictions as supplementary and retrieve actual evidence, Run B abandoned tool calls on **`13 / 14` completed runs** (`avg_tool_calls = 0.60` across 15 cases vs. `6.33` in Run A). Invalid/hallucinated `evidence_refs` IDs increased **`9x`** (`27` in Run B vs. `3` in Run A), including fabricated tool-like IDs (`scope_02_perf`, `ad_limits_scope_02_ad_24`) and treating predicted/invented numbers as confirmed outcomes (e.g., `case_06` Run B).
- **Decision accuracy on matched runs (`neither_503`, `n = 9`):** Run A beat Run B on hard-constraint compliance (`6 / 9` vs. `4 / 9`), exact ground-truth matches (`3 / 9` vs. `1 / 9`), mean allocation L1 error (`\$158.44` vs. `\$188.67`), mean pair Jaccard overlap (`0.4444` vs. `0.2222`), and invalid evidence refs (`3` vs. `20`).
- **Why Run A had fewer completions (`7 / 15` vs. `14 / 15`):** Run A suffered `5` transient HTTP `503 UNAVAILABLE` API outages and `3` `max_tool_calls=16` empty-response stops because it actually attempted `95` tool calls (`10–17` LLM turns/case) rather than answering in 1 turn with `0` tool calls. Avoiding `503`s by skipping tool verification yielded illegal, constraint-violating plans rather than usable reliability.

---

## 2. Experimental Setup & Frozen Model Verification

- **Agent Model & Parameters (Identical Across Run A & Run B):** `models/gemini-3.5-flash-lite`, Approach B (`build_approach_b_prompt`, minimal initial context), `temperature=0.0`, `max_tool_calls=16`, `response_mime_type="application/json"`, identical 8 read-only tools, identical `429` retry policy (`max_retries=5`), identical `as_of` cutoffs.
- **Frozen ML Artifact Verification (No Retraining Performed):**
  - Version: `2.0.0-zero-leakage`, experiment `A_no_date` (zero date encoding, `date_bins = None`), algorithm `hist_gradient_boosting` (`hgb_d6_lr05`) for both `confirmed_outcomes` (`val MAE = 24.28`, `test MAE = 23.38`, `test RMSE = 36.83`) and `outcomes_per_usd` (`val MAE = 0.0577`, `test MAE = 0.0550`, `test RMSE = 0.0710`).
  - Pre- and post-run SHA-256 verification confirmed identical frozen artifacts (`model_metadata.json`, `outcomes_model.joblib`, `rate_model.joblib`, `ml_final_test_predictions.csv`).
- **Case Selection (`seed = 42`):** Out of `37` sample cases in [sample_marketing_requests.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/sample_marketing_requests.csv), `24` had `>= 1` held-out test delivery in `test_delivery_ids` matching an eligible client `(ad_id, scope_id)` at `delivery_date <= as_of` and `outcome_reported_on <= as_of`. Selected `15` uniformly at random (`random.Random(42)`) without inspecting [sample_output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/dataset/sample_output.csv):
  - `case_04, case_05, case_06, case_07, case_08, case_11, case_12, case_13, case_14, case_23, case_27, case_30, case_31, case_32, case_35` (`13` `cost_per_outcome`, `2` `net_value`; note `max_confirmed_outcomes` had `0` eligible test cases in the `24`-case pool).
- **Saved Artifacts:**
  - Selection & isolation manifest: [ml_ab_selection_and_isolation.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_ab_selection_and_isolation.json)
  - Raw traces (`30` files): `code/evaluation/ml_ab_traces/{case_id}_run_{A|B}.json`
  - Evaluation results: [ml_ab_experiment_results.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_ab_experiment_results.json)
  - Experiment runner: [run_ab_ml_experiment.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/run_ab_ml_experiment.py) (production [code/main.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/main.py) unmodified)

---

## 3. Held-Out Mapping & Record- vs. Case-Level Isolation Audit

- **Ground-Truth Isolation:** Confirmed `sample_output.csv` was never opened during case selection, prompt construction, or Gemini runs (`verify_prompt_leakage_isolation` passed `0` hits across all 30 prompts), and was loaded only in `run_post_hoc_evaluation()` after all 30 trace files were written.
- **Record-Level Isolation (Verified `100%`):** Every prediction given in Run B came strictly from `test_delivery_ids` in `ml_final_test_predictions.csv` (`0` train/val rows exposed, `0` `actual` or `error` fields exposed), and every target test delivery satisfied `delivery_date <= as_of` and `outcome_reported_on <= as_of` (`compute_point_in_time_features` excluded all prior history with `delivery_date >= td.delivery_date` or `outcome_reported_on >= td.delivery_date`).
- **Case/Campaign-Level Limitation (Explicitly Recorded):** Complete case-level isolation was **not** achieved by the frozen `v2.0.0-zero-leakage` model (since retraining was prohibited). All `15` selected cases had sibling deliveries from the same case (`1–13` rows) and same campaign (`32–57` rows) in `train_delivery_ids`, and `5` cases (`case_04`, `case_06`, `case_11`, `case_32`, `case_35`) had post-`as_of` deliveries (`1–16` rows) of the same campaign in `train_delivery_ids`. Furthermore, only `1–3` eligible `(ad_id, scope_id)` pairs per case had held-out test records (never all eligible pairs for a case).

---

## 4. Aggregate Comparison Tables

### Full 15-Case Experiment (`n = 15` per Condition)

| Metric | Run A (`Approach B`, No ML) | Run B (`Approach B + Frozen HGB`) | Delta (`B - A`) |
| :--- | ---: | ---: | ---: |
| Valid JSON completions | 7 / 15 | 14 / 15 | +7 |
| API errors (`503 UNAVAILABLE`) | 5 | 1 | -4 |
| Parse / max-tool-call errors (`tools=16`) | 3 | 0 | -3 |
| Quota retries (`429`) | 7 | 1 | -6 |
| **Passed all hard constraints** | **6 / 15 (6 / 7 valid)** | **5 / 15 (5 / 14 valid)** | **-1 (-50.0 pp of valid)** |
| Funded (`>\$0`) runs passing all constraints | 5 / 6 | 0 / 9 | -5 |
| Budget reconciled (`alloc + unalloc == budget`) | 7 / 15 | 14 / 15 | +7 |
| All eligible ad/scope pairs considered | 1 / 15 | 0 / 15 | -1 |
| **Exact allocation matches vs. GT** | **3 / 15** | **1 / 15** | **-2** |
| Mean allocation L1 error (`\$`, incl. failures) | \$191.47 | \$188.20 | -\$3.27 |
| Mean pair Jaccard overlap (incl. failures) | 0.2667 | 0.1556 | -0.1111 |
| Invalid / hallucinated `evidence_refs` IDs | 3 | 27 | +24 (`9x`) |
| Total tool calls (avg / case) | 95 (6.33) | 9 (0.60) | -86 (-5.73) |
| Total tokens (`in / out / combined`) | 1,015,204 / 15,179 / 1,030,383 | 181,712 / 19,030 / 200,742 | -829,641 (-80.5%) |

### Matched Non-Outage Subsets (Controlling for External `503 UNAVAILABLE` Errors)

| Metric | `neither_503` (`n = 9`: A vs. B) | `both_valid_json` (`n = 7`: A vs. B) |
| :--- | :---: | :---: |
| **Passed all hard constraints** | **6 / 9 vs. 4 / 9** | **6 / 7 vs. 4 / 7** |
| **Exact GT allocation matches** | **3 / 9 vs. 1 / 9** | **3 / 7 vs. 1 / 7** |
| Mean allocation L1 error (`\$`) | **\$158.44 vs. \$188.67** (`+\$30.23` worse) | **\$99.43 vs. \$158.29** (`+\$58.86` worse) |
| Mean pair Jaccard overlap | **0.4444 vs. 0.2222** | **0.5714 vs. 0.2857** |
| Invalid `evidence_refs` IDs | **3 vs. 20** | **3 vs. 17** |
| Avg tool calls / case | 8.78 vs. 1.00 | 6.71 vs. 1.29 |

### Case Outcome Summary (`15` Cases)
- **Improved (constraint-compliant improvement):** **`2`** (`case_14`, `case_32`) — note `case_32` Run B allocated `\$0` safely vs. Run A `503`.
- **Worsened:** **`5`** (`case_05`, `case_06`, `case_08`, `case_27`, `case_30`).
- **Unchanged:** **`1`** (`case_13` — both exact `\$0` unallocated `\$200`).
- **Both failed / non-compliant:** **`7`** (`case_04`, `case_07`, `case_11`, `case_12`, `case_23`, `case_31`, `case_35`) — Run A hit `503` or `max_tool_calls=16`, while Run B hit `503` (`case_12`) or returned illegal constraint-violating plans (`6` cases).

---

## 5. Per-Case Breakdown (`15` Cases)

| Case (`Camp`) | Objective (Budget) | Held-Out Test Preds (`case_tr / camp_tr / fut_tr`) | Run A Outcome (Tools, L1, Constraints) | Run B Outcome (Tools, L1, Constraints) | Verdict | Notes & Supporting Evidence |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| `case_04` (`03`) | `cost_per_outcome` (`\$165`) | 2 (`12 / 53 / 3`) | Parse err (`16` tools, `\$330` L1) | Invalid alloc (`0` tools, `\$246` L1, **FAIL** caps) | `both_failed` | Run A hit tool limit; Run B funded `ad_13@scope_69=\$165` violating `cap=\$81` (`gt: ad_16@scope_69=\$81`). |
| `case_05` (`04`) | `cost_per_outcome` (`\$182`) | 1 (`13 / 51 / 0`) | Compliant `\$0` (`0` tools, `\$161` L1, **PASS**) | Illegal split (`0` tools, `\$343` L1, **FAIL** 6 violations) | **worsened** | Run B split `\$182` across `ad_19@scope_117` (pending secondary, over cap) + ineligible `scope_33`. |
| `case_06` (`05`) | `cost_per_outcome` (`\$160`) | 3 (`11 / 44 / 16`) | **EXACT GT** (`13` tools, `\$0` L1, `J=1.0`, **PASS**) | Illegal split (`0` tools, `\$320` L1, **FAIL** 4 violations) | **worsened** | Run A caught `ad_24` secondary breach (`20%`); Run B skipped tools, cited `scope_02_perf`, claimed false `43` confirmed downloads. |
| `case_07` (`06`) | `cost_per_outcome` (`\$200`) | 2 (`12 / 49 / 0`) | API `503` (`0` tools, `\$400` L1) | Illegal split (`0` tools, `\$343` L1, **FAIL** 6 violations) | `both_failed` | Run B funded `ad_29@scope_92=\$100` (pending secondary, cap `\$65`) + `ad_30@scope_48=\$100` (`16.7%` violation, cap `\$78`). |
| `case_08` (`07`) | `cost_per_outcome` (`\$131`) | 1 (`12 / 40 / 0`) | **EXACT GT** (`15` tools, `\$0` L1, `J=1.0`, **PASS**) | Compliant `\$0` (`9` tools, `\$82` L1, `J=0.0`, **PASS**) | **worsened** | Run A funded `ad_36@scope_119=\$82`; Run B investigated ML candidate `ad_33` and left `\$131` unallocated. |
| `case_11` (`10`) | `cost_per_outcome` (`\$200`) | 2 (`8 / 40 / 3`) | Parse err (`16` tools, `\$400` L1) | Illegal split (`0` tools, `\$344` L1, **FAIL** 6 violations) | `both_failed` | Run B skipped tools and funded `ad_48@scope_17` (`80%` violation) + ineligible `scope_21`. |
| `case_12` (`11`) | `net_value` (`\$125`) | 2 (`13 / 57 / 0`) | Parse err (`16` tools, `\$250` L1) | API `503` (`0` tools, `\$250` L1) | `both_failed` | Neither completed valid JSON cleanly. |
| `case_13` (`12`) | `cost_per_outcome` (`\$200`) | 1 (`11 / 44 / 0`) | **EXACT GT** `\$0` (`0` tools, `\$0` L1, **PASS**) | **EXACT GT** `\$0` (`0` tools, `\$0` L1, **PASS**) | `unchanged` | Both matched `gt={}` (`unalloc=\$200`), though Run B emitted `3` invalid evidence IDs vs. `1`. |
| `case_14` (`13`) | `cost_per_outcome` (`\$160`) | 2 (`11 / 43 / 0`) | Wrong ad/scope (`0` tools, `\$317` L1, **FAIL**) | Compliant `\$0` (`0` tools, `\$157` L1, **PASS**) | **improved** | Run A hallucinated wrong-campaign `ad_15@scope_108`; Run B stayed compliant by unallocating `\$160`. |
| `case_23` (`22`) | `cost_per_outcome` (`\$137`) | 1 (`12 / 50 / 0`) | API `503` (`0` tools, `\$274` L1) | Illegal alloc (`0` tools, `\$214` L1, **FAIL** 2 violations) | `both_failed` | Run B funded `ad_101@scope_59=\$137` exceeding `\$77` cap (`gt: ad_103@scope_59=\$77`). |
| `case_27` (`26`) | `net_value` (`\$197`) | 2 (`11 / 55 / 0`) | Compliant matched pairs (`19` tools, `\$66` L1, `J=1.0`, **PASS**) | Compliant `\$0` (`0` tools, `\$170` L1, `J=0.0`, **PASS**) | **worsened** | Run A fetched real reports and found both winning pairs (`ad_124@scope_26`, `ad_123@scope_07`); Run B skipped tools and allocated `\$0`. |
| `case_30` (`29`) | `cost_per_outcome` (`\$188`) | 3 (`9 / 41 / 0`) | Compliant `\$0` (`0` tools, `\$152` L1, **PASS**) | Illegal split (`0` tools, `\$36` L1, `J=1.0`, **FAIL** 4 violations) | **worsened** | Run B picked the 2 right pairs (`ad_137@scope_27`, `ad_135@scope_71`) but ignored caps (`\$94>\$81`, `\$94>\$71`) with `0` tool calls. |
| `case_31` (`30`) | `cost_per_outcome` (`\$151`) | 2 (`8 / 32 / 0`) | API `503` (`0` tools, `\$302` L1) | Illegal split (`0` tools, `\$158` L1, **FAIL** 3 violations) | `both_failed` | Run B funded pending-secondary `ad_140@scope_61` and exceeded `scope_61` cap (`\$151>\$79`). |
| `case_32` (`22`) | `cost_per_outcome` (`\$40`) | 1 (`1 / 50 / 1`) | API `503` (`0` tools, `\$80` L1) | Compliant `\$0` (`0` tools, `\$40` L1, **PASS**) | **improved** | Run A hit transient `503`; Run B returned valid JSON safely unallocating `\$40` (`gt: ad_102@scope_123=\$40`). |
| `case_35` (`17`) | `cost_per_outcome` (`\$70`) | 1 (`1 / 46 / 2`) | API `503` (`0` tools, `\$140` L1) | Illegal alloc (`0` tools, `\$120` L1, **FAIL** cap `0`) | `both_failed` | Run B funded `ad_75@scope_126=\$70` with `effective_cap=\$0` (`gt: ad_76@scope_126=\$50`). |

---

## 6. Discussion & Limitations Supporting **REMOVE ML**

1. **Limited sample size & missing objective coverage:** Evaluated `n = 15` cases (`5` Run A calls affected by transient `503` server load), with `0` `max_confirmed_outcomes` cases represented in the eligible held-out pool (`13` `cost_per_outcome`, `2` `net_value`). Even so, the behavioral failure mode in Run B (`13 / 14` completed runs calling `0` tools; `0 / 9` funded plans passing hard constraints) is stark and consistent.
2. **Record-level vs. case-level isolation:** Even *with* optimistic archive overlap (same-campaign siblings in `train_delivery_ids` and frozen `v2.0.0-zero-leakage` model weights trained up to `2026-12-09`) — which could only flatter ML accuracy relative to a strictly case-held-out model — Run B still performed substantially worse on constraint compliance and ground-truth allocation quality.
3. **Why frozen HGB predictions cannot justify the added complexity:**
   - The frozen HGB model has noisy efficiency predictions (`outcomes_per_usd` `MAE = 0.055`, `R² = 0.53`), covers only partial ad/scope pairs, and is blind to caps and secondary constraints.
   - Injecting statistical predictions into Approach B's minimal prompt anchors Gemini on partial numbers, suppresses tool calling (`0.60` vs. `6.33` calls/case), triples-to-9x hallucinatory source IDs (`27` vs. `3`), and destroys hard-constraint compliance (`35.7%` vs. `85.7%` on valid completions).
   - **Operational takeaway:** **Remove ML** from the decision pipeline. Instead, prioritize full-context retrieval (`Approach A`) or deterministic tool pre-fetching before LLM reasoning, which previously eliminated missed constraints and `max_tool_calls` exhaustion without statistical prediction anchoring.
