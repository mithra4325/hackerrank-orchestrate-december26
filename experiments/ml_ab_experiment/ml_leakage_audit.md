# Mandatory Zero-Leakage Audit Report (`v2.0.0-zero-leakage`)

## 1. Executive Summary

- **Audit Runner:** `run_mandatory_leakage_audit()` in `code/ml/leakage_audit.py`
- **Audit Gate:** Executed programmatically **after** training-only feature construction and validation model selection, and **before** any final-test prediction or scoring (`code/ml/train.py`, lines 375–397). Re-verified independently against `seed=42` (`1,399` train / `300` validation / `299` test).
- **Result:** **`10 / 10` mandatory checks PASSED** (`all_checks_passed: true`).
- **Previous Experiment Preservation:** Earlier chronological/CV results remain preserved in `code/evaluation/ml_data_audit_v1_temporal.md`, `code/evaluation/ml_model_comparison_v1_temporal.md`, and `code/evaluation/ml_experiment_results_v1_temporal.json`.

---

## 2. Why Earlier Naive Assumptions Were Hardened

Under a random 70/15/15 grouped split, naive chronological feature engineering would leak target information across two subtle paths:
1. **Unisolated `prior_*` histories:** If `prior_*` aggregates had looked up earlier `delivery_date` rows across all 1,998 deliveries, validation or test deliveries from earlier dates would have contributed their `confirmed_outcomes` and `spend_usd` to later training/test features. Fix: `build_split_isolated_feature_frame(..., train_indices=train_idx)` restricts the historical lookup pool strictly to `train_idx` rows (`delivery_date < cutoff_date`).
2. **Exact & Near-Duplicate Clusters:** Raw SQLite data contained 70 exact 6-tuple clones (`(ad_id, delivery_date, impressions, clicks, spend_usd, confirmed_outcomes)`), 1 same-date/same-delivery pair with different outcomes (`delivery_1061` vs `delivery_923`), 18 cross-date `(ad_id, impressions, clicks, spend_usd)` pairs, and 15 cross-ad `(campaign_id, impressions, clicks, spend_usd, confirmed_outcomes)` pairs. Fix: deduplicated exact clones (`1,998` remaining) and grouped all remaining near-duplicates into `1,979` connected-component `split_group_id`s (`19` multi-record groups, `38` records, max group size `2`) prior to random splitting.
3. **Date-derived leakage (`days_since_last_ad_delivery`):** Dropped from Experiment A and Experiment B (`RANDOM_SPLIT_NUMERIC_FEATURES`) so Experiment A contains zero date-derived features and Experiment B isolates solely the train-fitted `date_period` categorical variable.

---

## 3. Mandatory 10-Check Audit Matrix

| Check ID | Verification Scope | Verification Method | Observed Evidence | Status |
| :--- | :--- | :--- | :--- | :--- |
| **`1_target_separation`** | Target leakage & forbidden columns | Verified `confirmed_outcomes`, `outcomes_per_usd`, `cost_per_confirmed_outcome`, `click_to_outcome_rate`, `pending_outcomes`, `unavailable_outcomes`, `projected_outcomes`, `funnel_count` are absent from `feature_cols_a` and `feature_cols_b`; measured max Pearson $\|r\|$ with `confirmed_outcomes` on `train_idx`. | `forbidden_in_A=[]`, `forbidden_in_B=[]`; max training correlation `0.7878` (`spend_usd`). | **PASS** |
| **`2_no_post_outcome_features`** | Post-outcome leakage | Asserted exclusion of same-delivery post-outcome or post-delivery columns (`impressions`, `clicks`, `interactions`, `video_starts`, `ctr`, `cpc`, `secondary_count`, `secondary_rate`, `avg_completion_rate`, `total_cta_clicks`). | `forbidden_post_outcome_in_A=[]`, `forbidden_post_outcome_in_B=[]`. | **PASS** |
| **`3_no_identifier_leakage`** | IDs revealing targets | Asserted `delivery_id`, `case_id`, `campaign_id`, `ad_id`, `scope_id`, `split_group_id`, `outcome_report_id`, `secondary_report_id`, `delivery_date`, `outcome_reported_on`, `outcome_settles_on` are excluded from `feature_cols_a` and `feature_cols_b`. | `forbidden_ids_in_A=[]`, `forbidden_ids_in_B=[]`. | **PASS** |
| **`4_peer_exclusion`** | Peer campaigns mixed into eligible pool | Cross-checked all `ad_id` values across all 1,998 rows against `ads.sqlite` (`ad_source == 'peer'`). | `peer_ads_in_dataset_count=0` (`45` peer deliveries excluded upstream). | **PASS** |
| **`5_split_exclusivity_and_coverage`** | Split overlap & completeness | Verified zero pairwise index intersection and exact union coverage over all `1,998` indices. | `train_n=1399`, `val_n=300`, `test_n=299`; overlaps `train_val=0`, `train_test=0`, `val_test=0`; `union_matches_total=true`. | **PASS** |
| **`6_duplicate_and_near_duplicate_isolation`** | Exact & near-duplicate cross-split leakage | Checked 6-tuple duplicates, 5-tuple keys, `(ad_id, impressions, clicks, spend_usd)`, `(campaign_id, impressions, clicks, spend_usd, confirmed_outcomes)`, and `split_group_id` membership across splits. | `exact_6tuple_dups_in_dataset=0`; `cross_split_5tuple=0`; `cross_split_ad_impr_clicks_spend=0`; `cross_split_camp_impr_clicks_spend_outcomes=0`; `cross_split_group_ids=0`. | **PASS** |
| **`7_no_val_test_target_in_features`** | Counterfactual target perturbation test | Perturbed `confirmed_outcomes`, `spend_usd`, `clicks`, `impressions`, and `outcomes_per_usd` by `+1000.0` / `0.999` on all `val_idx` and `test_idx` records, rebuilt `df_a` and `df_b` from scratch, and compared `feature_cols` row-by-row against originals. | `experiment_A_features_invariant_to_val_test_perturbation=true`; `experiment_B_features_invariant_to_val_test_perturbation=true`. | **PASS** |
| **`8_preprocessing_fit_on_train_only`** | Imputer, Scaler, OneHotEncoder leakage | Verified fitted `SimpleImputer.statistics_` matches `np.nanmedian(X_tr)`, `StandardScaler.mean_` matches `imp.transform(X_tr).mean(axis=0)` within `1e-9` (and differs from full dataset mean), and `OneHotEncoder.categories_` equals exact `train_idx` value sets for all categoricals (including `date_period`). | `Experiment A`: `medians_match_train=true`, `scaler_means_match_train=true`, `scaler_differs_from_full_dataset=true`, `ohe_categories_train_only=true`. Same for `Experiment B`. | **PASS** |
| **`9_date_period_encoding_isolation`** | Date-period encoding & A/B parity | Verified Experiment A contains zero date features, `feature_cols_b[:-1] == feature_cols_a` with only `date_period` added, and 8 interval bounds `[min_train_date, max_train_date]` match `train_idx` dates (`2025-02-18` to `2026-12-09`). | `experiment_A_has_zero_date_features=true`; `only_difference_between_A_and_B_is_date_period=true`; `date_bins_fit_strictly_on_train_dates=true`. | **PASS** |
| **`10_test_isolation_protocol`** | Test isolation during selection/tuning | Logged selection protocol metadata verifying hyperparameters and winning model family per target were chosen on `validation_only` without fitting, tuning, or retraining on `test_idx`. | `selected_using_split="validation_only"`, `test_used_in_fit=false`, `test_used_in_tuning=false`, `retrained_on_val_or_test=false`. | **PASS** |

---

## 4. Reproducibility & Verification Commands

All 10 checks can be independently reproduced on the persisted dataset and saved artifacts (`code/ml/train.py`, `code/ml/leakage_audit.py`):

```powershell
$env:PYTHONPATH='code'; python -m ml.train
```

Independent post-run verification confirmed:
1. Re-running `grouped_random_train_val_test_split(..., seed=42)` produces identical `train_delivery_ids`, `val_delivery_ids`, and `test_delivery_ids` to `code/evaluation/ml_experiment_results.json`.
2. Re-running `run_mandatory_leakage_audit(...)` passes all `10 / 10` checks independently.
3. Saved pipelines (`code/ml/model/outcomes_model.joblib`, `code/ml/model/rate_model.joblib`) reproduce the `hist_gradient_boosting` `A_no_date` rows in `code/evaluation/ml_final_test_predictions.csv` (`299` unique test `delivery_id`s, `4,784` total evaluation rows across `2` experiments x `2` targets x `4` model families).
