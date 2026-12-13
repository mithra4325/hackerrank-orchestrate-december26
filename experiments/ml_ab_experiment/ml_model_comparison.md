# Zero-Leakage ML Model Comparison & Conclusions (`v2.0.0-zero-leakage`)

> **Preserved Historical Results:** Earlier chronological/grouped-CV findings (`within-campaign`, `global temporal`, `Campaign Group-5 CV`) remain untouched in [ml_model_comparison_v1_temporal.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_model_comparison_v1_temporal.md) and [ml_experiment_results_v1_temporal.json](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_experiment_results_v1_temporal.json).

---

## 1. Protocol Summary

- **Dataset & Split (`seed = 42`):** `1,998` deduplicated, settled campaign deliveries across `1,979` near-duplicate `split_group_id`s split into **Train (`1,399`, 70.02%)**, **Validation (`300`, 15.02%)**, and **Final Test (`299`, 14.96%)**.
- **Strict Selection & Isolation Rules:**
  - All `10 / 10` checks in `code/ml/leakage_audit.py` passed **before** any final-test prediction was computed (see [ml_leakage_audit.md](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_leakage_audit.md)).
  - Preprocessing (`SimpleImputer(strategy="median", add_indicator=True)` + `StandardScaler()` for numerics; `SimpleImputer(fill_value="__missing__")` + `OneHotEncoder(handle_unknown="ignore")` for categoricals) was fit solely inside `sklearn.pipeline.Pipeline` on `train_idx`.
  - Candidate hyperparameter configurations were compared strictly on **Validation (`n=300`)**; the winning pipeline per model family was evaluated **once** on **Final Test (`n=299`)** without retraining on validation or test records.
- **Per-Prediction Artifacts:** All `4,784` individual final-test predictions (`299` test deliveries x `2` experiments x `2` targets x `4` model families) are saved in [ml_final_test_predictions.csv](file:///c:/Users/mithr/Downloads/hackerrank-orchestrate-december26/code/evaluation/ml_final_test_predictions.csv).

---

## 2. Target 1: `confirmed_outcomes` Results (`n = 1,399 / 300 / 299`)

### Experiment A (`A_no_date` — 42 features, zero date features)

| Model Family | Selected Config (on Val) | Train MAE / RMSE / R² | Val MAE / RMSE / R² | Test MAE | Test RMSE | Test MedAE | Test R² | MAE vs Dummy | Derived Rate MAE / CPO MAE |
| :--- | :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `dummy_baseline` | `median` | 67.18 / 89.46 / -0.051 | 69.85 / 92.52 / -0.033 | 61.7224 | 79.0339 | 55.0000 | -0.0200 | — | 0.3498 / \$4.05 |
| `random_forest` | `rf_d12_leaf3` | 14.51 / 23.54 / 0.927 | 25.59 / 40.44 / 0.803 | 23.9877 | 37.2328 | 11.8261 | 0.7736 | **-61.14%** | 0.0548 / **\$1.58** |
| **`hist_gradient_boosting`** | **`hgb_d6_lr05`** | **12.65 / 18.88 / 0.953** | **24.28 / 38.40 / 0.822** | **23.3839** | **36.8280** | **11.1178** | **0.7785** | **-62.11%** | 0.0554 / \$1.60 |
| `svr` | `rbf_C50` | 21.35 / 38.50 / 0.805 | 28.24 / 44.84 / 0.757 | 25.3682 | 38.7219 | 13.7707 | 0.7552 | -58.90% | 0.0670 / \$1.82 |

### Experiment B (`B_with_date_period` — 43 features, + train-only 8-bin `date_period`)

| Model Family | Selected Config (on Val) | Train MAE / RMSE / R² | Val MAE / RMSE / R² | Test MAE | Test RMSE | Test MedAE | Test R² | MAE vs Dummy | Derived Rate MAE / CPO MAE |
| :--- | :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `dummy_baseline` | `median` | 67.18 / 89.46 / -0.051 | 69.85 / 92.52 / -0.033 | 61.7224 | 79.0339 | 55.0000 | -0.0200 | — | 0.3498 / \$4.05 |
| `random_forest` | `rf_d12_leaf3` | 14.51 / 23.53 / 0.927 | 25.70 / 40.53 / 0.802 | 23.9492 | 37.1951 | **11.0985** | 0.7741 | -61.20% | 0.0548 / **\$1.58** |
| **`hist_gradient_boosting`** | **`hgb_d5_lr03`** | 18.13 / 27.95 / 0.897 | **24.63 / 39.04 / 0.816** | **23.8708** | **36.5939** | 12.8678 | **0.7813** | **-61.33%** | 0.0557 / \$1.60 |
| `svr` | `rbf_C50` | 21.19 / 38.24 / 0.808 | 28.16 / 44.64 / 0.760 | 25.2252 | 38.6757 | 13.7412 | 0.7557 | -59.13% | 0.0668 / \$1.79 |

---

## 3. Target 2: `outcomes_per_usd` Results (`n = 1,399 / 300 / 299`)

### Experiment A (`A_no_date`)

| Model Family | Selected Config (on Val) | Train MAE / RMSE / R² | Val MAE / RMSE / R² | Test MAE | Test RMSE | Test MedAE | Test R² | MAE vs Dummy | Derived Outcomes MAE / R² |
| :--- | :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `dummy_baseline` | `median` | 0.0836 / 0.1070 / -0.019 | 0.0856 / 0.1119 / -0.027 | 0.0804 | 0.1048 | 0.0608 | -0.0182 | — | 31.30 / 0.616 |
| `random_forest` | `rf_d12_leaf3` | 0.0321 / 0.0414 / 0.847 | 0.0585 / 0.0785 / 0.495 | **0.0548** | 0.0711 | 0.0467 | 0.5311 | **-31.84%** | **23.86 / 0.781** |
| **`hist_gradient_boosting`** | **`hgb_d6_lr05`** | 0.0278 / 0.0363 / 0.883 | **0.0577 / 0.0783 / 0.497** | 0.0550 | **0.0710** | **0.0448** | **0.5324** | -31.59% | 24.09 / 0.770 |
| `svr` | `rbf_C1` | 0.0252 / 0.0348 / 0.892 | 0.0638 / 0.0868 / 0.383 | 0.0598 | 0.0785 | 0.0483 | 0.4278 | -25.62% | 25.88 / 0.728 |

### Experiment B (`B_with_date_period`)

| Model Family | Selected Config (on Val) | Train MAE / RMSE / R² | Val MAE / RMSE / R² | Test MAE | Test RMSE | Test MedAE | Test R² | MAE vs Dummy | Derived Outcomes MAE / R² |
| :--- | :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `dummy_baseline` | `median` | 0.0836 / 0.1070 / -0.019 | 0.0856 / 0.1119 / -0.027 | 0.0804 | 0.1048 | 0.0608 | -0.0182 | — | 31.30 / 0.616 |
| `random_forest` | `rf_d12_leaf3` | 0.0321 / 0.0414 / 0.847 | 0.0584 / 0.0784 / 0.496 | **0.0547** | **0.0710** | 0.0462 | **0.5320** | **-31.97%** | **23.73 / 0.782** |
| **`hist_gradient_boosting`** | **`hgb_d6_lr05`** | 0.0276 / 0.0359 / 0.885 | **0.0578 / 0.0785 / 0.495** | 0.0548 | 0.0713 | **0.0441** | 0.5287 | -31.84% | 24.01 / 0.769 |
| `svr` | `rbf_C1` | 0.0250 / 0.0344 / 0.894 | 0.0635 / 0.0865 / 0.387 | 0.0591 | 0.0783 | 0.0457 | 0.4311 | -26.49% | 25.44 / 0.735 |

*(Derived Cost-Per-Outcome MAE on `confirmed_outcomes > 0`, `n=297` or `296`: \$1.58–\$1.60 for RF/HGB vs \$1.79–\$1.82 for SVR and \$4.05 for Dummy.)*

---

## 4. Experiment A vs. Experiment B Comparison (`date_period` Effect)

| Comparison | `confirmed_outcomes` Test MAE (A -> B) | `confirmed_outcomes` Test R² (A -> B) | `outcomes_per_usd` Test MAE (A -> B) | `outcomes_per_usd` Test R² (A -> B) |
| :--- | :---: | :---: | :---: | :---: |
| `random_forest` | 23.9877 -> 23.9492 (`-0.0385`) | 0.7736 -> 0.7741 (`+0.0005`) | 0.0548 -> 0.0547 (`-0.0001`) | 0.5311 -> 0.5320 (`+0.0009`) |
| `hist_gradient_boosting` | 23.3839 -> 23.8708 (`+0.4869` worse) | 0.7785 -> 0.7813 (`+0.0028`) | 0.0550 -> 0.0548 (`-0.0002`) | 0.5324 -> 0.5287 (`-0.0037` worse) |
| `svr` | 25.3682 -> 25.2252 (`-0.1430`) | 0.7552 -> 0.7557 (`+0.0005`) | 0.0598 -> 0.0591 (`-0.0007`) | 0.4278 -> 0.4311 (`+0.0033`) |

**Takeaway:** Categorical `date_period` bins make **virtually zero practical difference** (`< 0.5` outcomes MAE and `<= 0.0007` rate MAE), and slightly hurt validation-selected `hist_gradient_boosting` MAE on `confirmed_outcomes` (`23.38 -> 23.87`) and test R² on `outcomes_per_usd` (`0.5324 -> 0.5287`).

---

## 5. Residual Distributions & Large-Error Case Analysis (Final Test, `A_no_date`)

### Residual Quantiles (`error = actual - predicted`)

| Model & Target | Mean Error | Std | P05 | P10 | P25 | P50 | P75 | P90 | P95 | Abs P90 | Abs Max |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `HGB` (`confirmed_outcomes`) | -0.99 | 36.81 | -63.52 | -42.86 | -12.81 | -0.87 | +9.09 | +40.33 | +63.76 | 63.74 | 179.18 |
| `RF` (`confirmed_outcomes`) | -0.44 | 37.23 | -62.77 | -43.19 | -11.87 | -0.20 | +11.33 | +46.25 | +58.85 | 62.16 | 199.69 |
| `SVR` (`confirmed_outcomes`) | +3.25 | 38.59 | -48.15 | -35.28 | -13.14 | -0.63 | +15.62 | +50.64 | +75.80 | 64.27 | 176.93 |
| `HGB` (`outcomes_per_usd`) | +0.0001 | 0.0710 | -0.1083 | -0.0830 | -0.0485 | -0.0011 | +0.0430 | +0.0755 | +0.0983 | 0.1083 | 0.3365 |
| `RF` (`outcomes_per_usd`) | -0.0003 | 0.0711 | -0.1024 | -0.0844 | -0.0502 | -0.0024 | +0.0405 | +0.0818 | +0.1151 | 0.1064 | 0.3188 |

**Interpretation:** For `confirmed_outcomes` (dataset mean `95.96`), median absolute error (`11.12`) is modest, **but 10% of test predictions are off by `> 63.7` outcomes**, up to **`179.18`**. For `outcomes_per_usd` (dataset mean `0.221`), MAE (`0.055`) represents `~25%` relative error against the mean rate, and 10% of test errors exceed `±0.108` outcomes/USD.

### Top 5 Largest Test Errors (`A_no_date`, `hist_gradient_boosting`)

- **`confirmed_outcomes`:**
  1. `delivery_1397` (`campaign_04`, `ad_21`, `2026-11-22`, spend `\$1,673.82`, `prior_ad=0`): actual **`180.0`**, predicted **`359.18`** (`error = -179.18`) — large unseen-ad spend extrapolated from campaign rate.
  2. `delivery_814` (`campaign_15`, `ad_67`, `2026-12-04`, spend `\$1,007.36`, `prior_ad=6`): actual **`384.0`**, predicted **`213.85`** (`error = +170.15`).
  3. `delivery_1435` (`campaign_15`, `ad_68`, `2026-12-03`, spend `\$929.60`, `prior_ad=7`): actual **`90.0`**, predicted **`222.60`** (`error = -132.60`).
  4. `delivery_580` (`campaign_09`, `ad_42`, `2026-03-06`, spend `\$495.12`, `prior_ad=3`): actual **`208.0`**, predicted **`95.94`** (`error = +112.06`).
  5. `delivery_1021` (`campaign_02`, `ad_09`, `2026-12-04`, spend `\$1,718.73`, `prior_ad=4`): actual **`338.0`**, predicted **`227.22`** (`error = +110.78`).
- **`outcomes_per_usd`:**
  1. `delivery_713` (`campaign_30`, `ad_187`, `2026-10-27`, spend `\$170.35`, `prior_ad=0`): actual **`0.5283`**, predicted **`0.1918`** (`error = +0.3365`).
  2. `delivery_709` (`campaign_30`, `ad_187`, `2026-10-24`, spend `\$170.35`, `prior_ad=0`): actual **`0.5283`**, predicted **`0.2266`** (`error = +0.3017`).
  3. `delivery_580` (`campaign_09`, `ad_42`, `2026-03-06`, spend `\$495.12`, `prior_ad=3`): actual **`0.4201`**, predicted **`0.1681`** (`error = +0.2520`).
  4. `delivery_2422` (`campaign_19`, `ad_85`, `2026-03-20`, spend `\$456.88`, `prior_ad=0`): actual **`0.4728`**, predicted **`0.2747`** (`error = +0.1981`).
  5. `delivery_517` (`campaign_22`, `ad_102`, `2026-07-02`, spend `\$36.00`, `prior_ad=1`): actual **`0.5000`**, predicted **`0.3289`** (`error = +0.1711`).

---

## 6. Per-Campaign Generalization Breakdown (`A_no_date`, `HGB`, Final Test)

Model reliability varies dramatically across campaigns:
- **Worst `confirmed_outcomes` test campaigns:**
  - `campaign_15` (`n=4`, mean `193.75`): `MAE = 86.84`, `RMSE = 109.63`, **`R² = 0.0558`**
  - `campaign_04` (`n=9`, mean `107.78`): `MAE = 36.63`, `RMSE = 65.30`, **`R² = 0.1555`**
  - `campaign_16` (`n=11`, mean `45.64`): `MAE = 12.73`, `RMSE = 16.43`, `R² = 0.2837`
  - `campaign_29` (`n=14`, mean `53.71`): `MAE = 27.95`, `RMSE = 35.93`, `R² = 0.2931`
- **Worst `outcomes_per_usd` test campaigns (worse than campaign test mean / dummy):**
  - `campaign_03` (`n=10`): `HGB MAE = 0.0696` vs `Dummy MAE = 0.0414`, **`R² = -2.6093`**
  - `campaign_09` (`n=6`): `HGB MAE = 0.0853`, **`R² = -0.5553`**
  - `campaign_27` (`n=5`): `HGB MAE = 0.0839` vs `Dummy MAE = 0.0803`, **`R² = -0.4569`**
  - `campaign_29` (`n=14`): `HGB MAE = 0.0668`, **`R² = -0.0314`**
- **Strongest test campaigns:** `campaign_28` (`n=12`, outcomes `MAE = 6.66`, `R² = 0.9784`; rate `MAE = 0.0339`, `R² = 0.8225`), `campaign_17` (`n=8`, outcomes `MAE = 12.32`, `R² = 0.8897`; rate `MAE = 0.0270`, `R² = 0.8317`), `campaign_26` (`n=11`, outcomes `MAE = 20.28`, `R² = 0.8601`; rate `MAE = 0.0343`, `R² = 0.7879`).

---

## 7. Direct Evidence-Based Answers (Section 9 Questions)

1. **Does Random Forest predict `confirmed_outcomes` accurately?**
   Moderately on central cases, but with substantial tail error. On Final Test (`A_no_date`), `random_forest` achieves `MAE = 23.99`, `RMSE = 37.23`, `MedAE = 11.83`, `R² = 0.7736`, improving `61.14%` over Dummy MAE (`61.72`). However, `90%` absolute error is `62.16` outcomes (vs dataset mean `95.96`), and train-to-test gap (`R² 0.927 -> 0.774`) shows noticeable overfitting to training histories.
2. **Does HistGradientBoosting perform better?**
   Marginally better overall, though virtually tied with Random Forest. `hist_gradient_boosting` wins Validation selection across all 4 `(experiment, target)` cells, and on Final Test (`A_no_date`) beats RF slightly on `confirmed_outcomes` (`MAE 23.38` vs `23.99`, `R² 0.7785` vs `0.7736`) while essentially tying RF on `outcomes_per_usd` (`MAE 0.0550` vs `0.0548`, `RMSE 0.0710` vs `0.0711`, `R² 0.5324` vs `0.5311`).
3. **Does SVR provide any useful improvement?**
   Yes over Dummy, **no** relative to the tree models. `svr` (`rbf_C50` / `rbf_C1`) beats Dummy strongly (`confirmed_outcomes` Test `R² = 0.7552`, `MAE = 25.37`; `outcomes_per_usd` Test `R² = 0.4278`, `MAE = 0.0598`), **but trails both RF and HGB on every target and experiment**. On `outcomes_per_usd`, `svr` exhibits strong train-to-test overfitting (`Train R² = 0.892` -> `Val R² = 0.383` -> `Test R² = 0.428`).
4. **How much better are the models than the Dummy baseline?**
   Substantially better in regression variance explained and MAE reduction:
   - On `confirmed_outcomes` (`Test`): HGB cuts MAE by **`62.11%`** (`61.72 -> 23.38`) and RMSE by **`53.40%`** (`79.03 -> 36.83`), raising `R²` from `-0.0200` to `0.7785` (largely because models know `spend_usd`).
   - On `outcomes_per_usd` (`Test`, where `spend_usd` scaling is already divided out): HGB/RF cut MAE by **`31.6%–32.0%`** (`0.0804 -> 0.0548`) and raise `R²` from `-0.0182` to `0.531–0.532`. Notice that even Dummy median outcomes combined with actual spend would yield `outcomes` MAE `31.30`, so the true non-trivial efficiency gain over spend scaling on `outcomes` is **`~24%` MAE reduction (`31.30 -> 23.86`)**.
5. **Does categorical `date_period` encoding improve predictions?**
   **No meaningful improvement.** Adding 8 train-fitted date bins barely shifts test scores (`RF outcomes MAE 23.99 -> 23.95`; `HGB outcomes MAE 23.38 -> 23.87` worse; `HGB rate R² 0.5324 -> 0.5287` worse; `RF rate R² 0.5311 -> 0.5320`).
6. **Is the improvement consistent across both prediction targets?**
   Model ranking consistency (`HGB ≈ RF > SVR >> Dummy`) holds across both targets, **but predictive strength drops sharply when moving from `confirmed_outcomes` (`R² ≈ 0.78`) to `outcomes_per_usd` (`R² ≈ 0.53`)**. Much of `confirmed_outcomes` predictability is driven directly by `spend_usd` volume (`r = 0.788`), whereas predicting true unit efficiency (`outcomes_per_usd`) retains high unexplained noise (`std_error = 0.071` on mean `0.221`). Also, `date_period` does not improve either target consistently.
7. **Are the errors small enough to be useful for campaign allocation?**
   **Only as rough secondary guidance with wide uncertainty intervals — NOT for primary budget decisions or replacing historical A/B and delivery evidence.** Typical `outcomes_per_usd` error (`MAE = 0.055`, P90 abs error `0.108`) corresponds to `±25%–50%` swing in expected efficiency and `~$1.60` MAE in derived Cost-Per-Outcome (where actual median CPO is `~$4.85`). Two competing ads differing by less than `0.08–0.10 outcomes/USD` cannot be reliably separated by the ML model alone.
8. **Are predictions reliable across different campaigns, or do they depend heavily on campaign-specific patterns?**
   They **depend heavily on campaign-specific historical support and vary sharply by campaign**:
   - Campaigns with stable ad/spend patterns (`campaign_28`, `campaign_17`, `campaign_26`) reach `rate R² = 0.79–0.83`.
   - Campaigns with volatile conversion dynamics or sparse priors fail badly on rate efficiency (`campaign_03` `rate R² = -2.61`, `campaign_09` `-0.56`, `campaign_27` `-0.46`, `campaign_29` `-0.03`) and yield high absolute errors on new/unseen ads (`delivery_1397` off by `-179` outcomes when `prior_ad_deliveries = 0`; `delivery_713`/`709` off by `+0.34`/`+0.30` outcomes/USD when `prior_ad_deliveries = 0`).

---

## 8. Reproduction & Integration Recommendation

- **Reproduce Training + Leakage Audit + Final Test Evaluation:**
  ```powershell
  $env:PYTHONPATH='code'; python -m ml.train
  ```
- **Reproduce Inference Example (`ad_13`, `scope_29`, `as_of=2026-06-05`, `$110`):**
  ```powershell
  $env:PYTHONPATH='code'; python -m ml.predict
  ```
- **Recommendation on Integration:** Keep ML **unintegrated** from automated budget decisions for now (per project scope). If surfaced later as an advisory signal to the LLM agent, it must strictly display the wide uncertainty (`outcomes_80pct_interval`), prior delivery support count (`prior_ad_deliveries_by_cutoff`), and defer always to settled delivery/A/B evidence and deterministic eligibility/cap/secondary-constraint rules.
