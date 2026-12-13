# ML Model Comparison & Integration Assessment

## 1. Experimental Setup

- **Dataset:** `1,998` deduplicated, settled campaign deliveries (`code/ml/data_builder.py`) with strictly prior temporal features (`code/ml/features.py`).
- **Preprocessing Pipelines (`code/ml/train.py`):** Fit strictly on training folds via `ColumnTransformer` (`SimpleImputer(strategy="median", add_indicator=True)` + `StandardScaler()` for numeric features; `SimpleImputer(fill_value="__missing__")` + `OneHotEncoder(handle_unknown="ignore")` for categoricals).
- **Models Compared:**
  1. `dummy_median` (`DummyRegressor(strategy="median")`)
  2. `prior_rate_heuristic` (`spend_usd * prior_ad_outcomes_per_usd`, falling back to `prior_camp_outcomes_per_usd`, then training median rate)
  3. `ridge` (`Ridge(alpha=10.0)`)
  4. `svr_rbf` (`SVR(kernel="rbf", C=10.0)`)
  5. `random_forest` (`RandomForestRegressor(n_estimators=200, max_depth=10, min_samples_leaf=5, random_state=42)`)
  6. `hist_gradient_boosting` (`HistGradientBoostingRegressor(max_iter=200, max_depth=5, learning_rate=0.05, min_samples_leaf=20, l2_regularization=1.0, random_state=42)`)
- **Validation Regimes:**
  1. **Within-Campaign Temporal Split (`1,443` train / `555` val):** Latest ~20% of unique `delivery_date`s held out per campaign.
  2. **Global Chronological Split (`1,593` train `< 2026-10-25` / `405` val `>= 2026-10-25`):** Strict global date cutoff (includes 4 late-starting unseen campaigns in validation).
  3. **Campaign-Grouped 5-Fold CV (`n = 1,998`):** `GroupKFold` by `campaign_id` (evaluates generalization to unseen campaigns).

---

## 2. Task A Results: Predicting `confirmed_outcomes`

### Within-Campaign Temporal Split (`1,443` train / `555` val)

| Model | Train MAE | Val MAE | Val RMSE | Val MedAE | Val R² | Val Derived CPO MAE (USD) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dummy_median` | 68.34 | 65.21 | 77.32 | 66.00 | -0.076 | 3.63 |
| `prior_rate_heuristic` | 46.64 | 24.43 | 44.67 | 11.03 | 0.641 | 2.02 |
| `ridge` | 33.04 | 27.65 | 38.31 | 18.61 | 0.736 | 2.71 |
| `svr_rbf` | 32.77 | 30.60 | 43.69 | 23.07 | 0.656 | 2.16 |
| **`random_forest`** | **19.73** | **17.86** | **32.69** | **5.85** | **0.808** | **1.35** |
| `hist_gradient_boosting` | 18.63 | 19.86 | 34.03 | 8.68 | 0.792 | 1.69 |

### Global Temporal Split (`1,593` / `405`) & Campaign-Grouped 5-Fold CV (`1,998`)

| Model | Global Train MAE | Global Val MAE | Global Val R² | Group-5 CV Train MAE | Group-5 CV OOF MAE | Group-5 CV OOF R² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dummy_median` | 63.55 | 79.45 | -0.117 | 66.72 | 67.10 | -0.062 |
| `prior_rate_heuristic` | 39.14 | 45.73 | 0.392 | 40.48 | 40.50 | 0.348 |
| `ridge` | 29.05 | 39.41 | 0.671 | 29.69 | 35.15 | 0.668 |
| `svr_rbf` | 28.21 | 39.77 | 0.595 | 28.96 | 34.68 | 0.616 |
| **`random_forest`** | **17.03** | **31.91** | **0.729** | **17.49** | **28.95** | **0.723** |
| `hist_gradient_boosting` | 16.31 | 33.03 | 0.719 | 16.63 | 29.03 | **0.727** |

---

## 3. Task B Results: Predicting `outcomes_per_usd`

### Within-Campaign Temporal Split (`1,443` train / `555` val)

| Model | Train MAE | Val MAE | Val RMSE | Val R² | Derived Outcomes MAE | Derived Outcomes R² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dummy_median` | 0.0818 | 0.0878 | 0.1173 | -0.110 | 23.61 | 0.629 |
| `prior_rate_heuristic` | 0.0893 | 0.0922 | 0.1215 | -0.190 | 24.43 | 0.641 |
| `ridge` | 0.0604 | 0.0617 | 0.0805 | 0.478 | 18.29 | 0.809 |
| `svr_rbf` (overfit) | 0.0204 | 0.0779 | 0.1011 | 0.176 | 24.27 | 0.639 |
| `random_forest` | 0.0419 | 0.0539 | 0.0679 | 0.629 | 17.64 | 0.826 |
| **`hist_gradient_boosting`** | **0.0384** | **0.0534** | **0.0674** | **0.633** | **17.16** | **0.827** |

### Global Temporal & Campaign-Grouped 5-Fold CV (`outcomes_per_usd`)

- **Global Temporal Val MAE / R²:** `random_forest` (`0.0584` / `0.503`) > `hist_gradient_boosting` (`0.0610` / `0.440`) > `ridge` (`0.0647` / `0.366`) > `svr_rbf` (`0.0759` / `0.134`) > `dummy_median` (`0.0832` / `-0.045`).
- **Campaign-Grouped 5-Fold OOF MAE / R²:** `random_forest` (`0.0602` / `0.469`) ≈ `hist_gradient_boosting` (`0.0603` / `0.462`) > `ridge` (`0.0689` / `0.296`) > `svr_rbf` (`0.0803` / `0.051`).

---

## 4. Key Findings, Overfitting Diagnostics & Top Features

- **Best-Performing Models:** `RandomForestRegressor` for `confirmed_outcomes` (`val MAE = 17.86`, `R² = 0.808` within-campaign; `31.91` global; `28.95` grouped CV) and `HistGradientBoostingRegressor` / `RandomForestRegressor` for `outcomes_per_usd` (`val MAE = 0.0534` within-campaign; `0.0584` global). Both beat `DummyRegressor` and `prior_rate_heuristic` across every split.
- **Overfitting Indicators:**
  - `SVR (RBF)` severely overfit `outcomes_per_usd` (`train MAE 0.0204, R² 0.930` vs. `val MAE 0.0779, R² 0.176`), confirming that RBF kernel memorizes training combinations on this tabular feature set.
  - Tree models show an expected train-to-unseen-campaign gap (`17.49 -> 28.95` MAE in `GroupKFold`) when predicting brand-new campaigns with zero prior campaign deliveries.
- **Top Permutation Importances (Within-Campaign Validation, `confirmed_outcomes`):**
  1. `spend_usd` (`+20.23` MAE increase) & `log_spend_usd` (`+20.06`)
  2. `eligible` (`+3.29`)
  3. `expected_outcomes_from_camp_prior` (`+1.67`)
  4. `ad_copy_len` (`+0.63`), `age_band` (`+0.23`), `prior_camp_spend_sum` (`+0.16`), `has_scope_cap` (`+0.10`)

---

## 5. Reproducible Training & Prediction Usage

### Reproducible Training Command (Windows PowerShell / bash)
```powershell
$env:PYTHONPATH='code'; python -m ml.train
```
*(Or on macOS/Linux: `PYTHONPATH=code python3 -m ml.train`)*

Outputs saved:
- `code/ml/model/outcomes_model.joblib`
- `code/ml/model/rate_model.joblib`
- `code/ml/model/model_metadata.json`
- `code/evaluation/ml_experiment_results.json`

### Example Prediction (`code/ml/predict.py`)
Running `$env:PYTHONPATH='code'; python -m ml.predict` for `case_01` eligible booking `ad_13` in `scope_29` (Seattle) at `as_of = 2026-06-05` with `proposed_spend_usd = 110.0`:

```json
{
  "ad_id": "ad_13",
  "scope_id": "scope_29",
  "campaign_id": "campaign_03",
  "scope_eligible": 1,
  "prediction_cutoff": "2026-06-05",
  "proposed_spend_usd": 110.0,
  "predictions": {
    "predicted_confirmed_outcomes": {
      "value": 23.31,
      "unit": "count",
      "status": "projected",
      "model_id": "outcomes_random_forest",
      "model_version": "1.0.0"
    },
    "predicted_outcomes_per_usd": {
      "value": 0.1494,
      "unit": "outcomes_per_usd",
      "status": "projected",
      "model_id": "rate_hist_gradient_boosting",
      "model_version": "1.0.0"
    },
    "derived_cost_per_confirmed_outcome_usd": {
      "value": 4.72,
      "unit": "USD",
      "status": "projected"
    }
  },
  "uncertainty": {
    "outcomes_80pct_interval": [0.0, 50.71],
    "outcomes_val_mae": 17.8554,
    "rate_val_mae": 0.0534
  },
  "training_coverage": {
    "prior_ad_deliveries_by_cutoff": 24,
    "prior_ad_region_deliveries_by_cutoff": 17,
    "prior_campaign_deliveries_by_cutoff": 70,
    "prior_ad_outcomes_per_usd": 0.1666,
    "prior_campaign_outcomes_per_usd": 0.1845,
    "total_model_training_rows": 1998
  }
}
```

- **Inputs:** `(ad_id, scope_id, as_of, proposed_spend_usd)` — looks up `ads.sqlite` and `case_scopes.sqlite` and builds historical priors strictly from deliveries with `delivery_date <= as_of` and `outcome_reports.reported_on <= as_of`.
- **Outputs:** Projected `confirmed_outcomes`, `outcomes_per_usd`, `derived_cost_per_confirmed_outcome_usd`, empirical 80% residual interval and validation MAE, training coverage counts, and explicit `limitations`.

---

## 6. Integration Recommendation

- **Recommendation:** **Optional advisory evidence only — do NOT let ML decide allocations or replace settled historical metrics.**
- **Justification:**
  - While `RandomForest` and `HistGradientBoosting` beat baselines substantially (`R² = 0.808` vs. `-0.076` dummy / `0.641` heuristic), the out-of-sample `outcomes_val_mae` of `17.86` outcomes (`80%` residual interval `[0.0, 50.71]` on a `$110` spend example) is large relative to typical request-level booking volumes (`5–25` outcomes).
  - Furthermore, the agent's hardest failures observed in `context_strategy_comparison.md` were **deterministic constraint violations** (exceeding scope caps, funding untested/ineligible ads, missing `inspect_creative`, or `max_tool_calls` exhaustion) rather than lack of ML forecasts.
  - Therefore, integrating `predict_ad_scope_performance` as an **advisory tool** (strictly tagged `status: "projected"` for forecasting/uncertainty scenarios or tie-breaking when requests explicitly ask for projections) is helpful, **provided** confirmed historical evidence and the deterministic validator remain strictly authoritative over eligibility, scope/ad limits, secondary compliance, and budget reconciliation.
