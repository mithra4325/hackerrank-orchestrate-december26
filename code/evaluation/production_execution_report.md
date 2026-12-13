# Production Execution Report (`500` Scored Requests — Through `case_103`)

## 1. Execution Configuration

- **Runner entrypoint:** [code/storage.py](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/storage.py) (`run_production_workload` resumed from `case_101` with `primary_model="models/gemini-3.5-flash-lite"`, `fallback_models=[]`, `max_consecutive_api_failures=3`)
- **Architecture:** Approach A full initial context, Gemini agent loop (`max_tool_calls=16`), bounded retries (`max_api_retries=2`), bounded regenerations (`max_regenerations=2`), independent Python validation (`code/validation/`), `0` ML dependencies (`code/ml/` untouched)
- **Checkpoint root:** `code/runs/production/` (`checkpoint_state.json`, `cases/<case_id>.json`)
- **Output CSV:** [output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/output.csv)

---

## 2. Run 4 Summary (`case_101` .. `case_103`) vs. Cumulative Totals

| Execution Metric | Previous Checkpoint | Run 4 (`case_101`..`case_103`) | Cumulative State (`52 / 500`) |
| --- | ---: | ---: | ---: |
| Cases skipped (already passed) | `—` | `49` (`case_36`..`case_100`) | `—` |
| Completed & passed validation | `49` | **`+3`** (`case_101`, `case_102`, `case_103`) | **`52 / 500`** |
| Failed cases | `0` | **`0`** | **`0`** |
| Pending cases remaining | `451` | `—` | **`448`** (`case_106`..`case_643`) |
| Consecutive Gemini non-response failures before stop | `—` | `0` (stopped manually on `"okay enough stop"` during `case_106`) | `—` |
| Regeneration rounds in Run 4 | `23` | `2` (`case_102`, `case_103`) | `25` |
| Tool calls in Run 4 | `94` | `8` (`5` on `case_101`, `3` on `case_103`) | `102` |
| API requests (`turns + multimodal`) | `195` | `17` (`15` turns + `2` mm calls) | **`212`** (`195` + `17`) |
| Combined tokens (`in / out / total`) | `1,799,262 / 170,802 / 1,970,064` | **`143,000 / 10,923 / 153,923`** | **`1,942,262 / 181,725 / 2,123,987`** |
| Observed API cost | `$0.00` (Free Tier) | **`$0.00` (Free Tier)** | **`$0.00` (Free Tier)** |

- **Run 4 transient API retry:** `1` transient `503 UNAVAILABLE` retry on `case_101` (`wait_seconds=10.0`, succeeded on retry); `0` quota exhaustion errors and `0` unrecovered failures (`consecutive_api_failures = 0` when stopped by user).

---

## 3. Cumulative Model Breakdown (`52` Persisted Cases)

| Model | Attributed Cases | Agent Turns | Multimodal Calls | Input Tokens | Output Tokens | Total Tokens | Cost (Free Tier) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `models/gemini-3.5-flash-lite` | 49 | 139 | 9 | 1,337,308 | 169,271 | 1,506,579 | `$0.00` |
| `models/gemini-3.1-flash-lite` | 3 | 56 | 8 | 604,954 | 12,454 | 617,408 | `$0.00` |
| **Total** | **52** | **195** | **17** | **1,942,262** | **181,725** | **2,123,987** | **`$0.00`** |

- **Root [output.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/output.csv):** Reconstructed deterministically via `--export-only` with `52` unique, validated rows (`validated_rows=52`, `failed_rows_count=0`, `is_full_500_complete=false`).
