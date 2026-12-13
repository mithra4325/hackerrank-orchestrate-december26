"""Train, compare, and persist ML models for ad/scope outcome prediction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVR

from .data_builder import (
    assign_near_duplicate_groups,
    build_delivery_dataset,
    compute_data_audit,
)
from .evaluation import (
    campaign_grouped_splits,
    compute_regression_metrics,
    global_temporal_split,
    grouped_random_train_val_test_split,
    within_campaign_temporal_split,
)
from .features import (
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    RANDOM_SPLIT_CATEGORICAL_FEATURES_NO_DATE,
    RANDOM_SPLIT_CATEGORICAL_FEATURES_WITH_DATE,
    RANDOM_SPLIT_NUMERIC_FEATURES,
    build_split_isolated_feature_frame,
    build_temporal_feature_frame,
)
from .leakage_audit import run_mandatory_leakage_audit


MODEL_DIR = Path(__file__).resolve().parent / "model"
EVAL_DIR = Path(__file__).resolve().parent.parent / "evaluation"
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def build_preprocessor(
    dense_output: bool = False,
    numeric_cols: list[str] | None = None,
    categorical_cols: list[str] | None = None,
) -> ColumnTransformer:
    """Create a leak-free sklearn ColumnTransformer for numeric and categorical features."""
    num_cols = numeric_cols if numeric_cols is not None else NUMERIC_FEATURES
    cat_cols = categorical_cols if categorical_cols is not None else CATEGORICAL_FEATURES
    num_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
            ("scaler", StandardScaler()),
        ]
    )
    ohe_kwargs: dict[str, Any] = {"handle_unknown": "ignore"}
    if dense_output:
        ohe_kwargs["sparse_output"] = False
    cat_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="constant", fill_value="__missing__")),
            ("encoder", OneHotEncoder(**ohe_kwargs)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", num_pipe, num_cols),
            ("cat", cat_pipe, cat_cols),
        ],
        remainder="drop",
    )


def _make_candidate_configs(target_kind: str) -> dict[str, list[tuple[str, Any, bool]]]:
    """Return candidate configurations per model family for validation-only selection."""
    svr_eps = 1.0 if target_kind == "outcomes" else 0.02
    return {
        "dummy_baseline": [
            ("median", DummyRegressor(strategy="median"), False),
        ],
        "svr": [
            ("rbf_C1", SVR(kernel="rbf", C=1.0, epsilon=svr_eps), False),
            ("rbf_C10", SVR(kernel="rbf", C=10.0, epsilon=svr_eps), False),
            ("rbf_C50", SVR(kernel="rbf", C=50.0, epsilon=svr_eps), False),
        ],
        "random_forest": [
            (
                "rf_d8_leaf5",
                RandomForestRegressor(
                    n_estimators=200,
                    max_depth=8,
                    min_samples_leaf=5,
                    random_state=42,
                    n_jobs=-1,
                ),
                False,
            ),
            (
                "rf_d12_leaf3",
                RandomForestRegressor(
                    n_estimators=200,
                    max_depth=12,
                    min_samples_leaf=3,
                    random_state=42,
                    n_jobs=-1,
                ),
                False,
            ),
            (
                "rf_full_leaf5",
                RandomForestRegressor(
                    n_estimators=200,
                    max_depth=None,
                    min_samples_leaf=5,
                    random_state=42,
                    n_jobs=-1,
                ),
                False,
            ),
        ],
        "hist_gradient_boosting": [
            (
                "hgb_d4_lr05",
                HistGradientBoostingRegressor(
                    max_iter=250,
                    max_depth=4,
                    learning_rate=0.05,
                    min_samples_leaf=20,
                    l2_regularization=1.0,
                    random_state=42,
                ),
                True,
            ),
            (
                "hgb_d6_lr05",
                HistGradientBoostingRegressor(
                    max_iter=250,
                    max_depth=6,
                    learning_rate=0.05,
                    min_samples_leaf=15,
                    l2_regularization=1.0,
                    random_state=42,
                ),
                True,
            ),
            (
                "hgb_d5_lr03",
                HistGradientBoostingRegressor(
                    max_iter=250,
                    max_depth=5,
                    learning_rate=0.03,
                    min_samples_leaf=20,
                    l2_regularization=1.0,
                    random_state=42,
                ),
                True,
            ),
        ],
    }


def _residual_summary(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    """Compute residual distribution quantiles on evaluation predictions."""
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.clip(np.asarray(y_pred, dtype=float), 0.0, None)
    res = y_t - y_p
    abs_res = np.abs(res)
    return {
        "mean_error": round(float(np.mean(res)), 4),
        "std_error": round(float(np.std(res)), 4),
        "p05": round(float(np.quantile(res, 0.05)), 4),
        "p10": round(float(np.quantile(res, 0.10)), 4),
        "p25": round(float(np.quantile(res, 0.25)), 4),
        "p50": round(float(np.quantile(res, 0.50)), 4),
        "p75": round(float(np.quantile(res, 0.75)), 4),
        "p90": round(float(np.quantile(res, 0.90)), 4),
        "p95": round(float(np.quantile(res, 0.95)), 4),
        "abs_p90": round(float(np.quantile(abs_res, 0.90)), 4),
        "abs_max": round(float(np.max(abs_res)), 4),
    }


def run_zero_leakage_experiment(
    seed: int = 42,
    n_date_periods: int = 8,
) -> dict[str, Any]:
    """Execute strict 70/15/15 grouped random split, mandatory leakage audit, and Experiment A vs B."""
    import csv

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Dataset preparation & integrity audit
    audit = compute_data_audit()
    records, build_stats = build_delivery_dataset(as_of_cutoff=None, deduplicate_clones=True)
    group_stats = assign_near_duplicate_groups(records)

    # 2. Reproducible 70/15/15 grouped random split (test stays untouched until Step 5)
    train_idx, val_idx, test_idx, split_meta = grouped_random_train_val_test_split(
        records=records,
        group_key="split_group_id",
        train_frac=0.70,
        val_frac=0.15,
        test_frac=0.15,
        seed=seed,
    )

    # 3. Build strictly split-isolated feature frames (only train_idx labels enter prior_* history)
    df_a, _ = build_split_isolated_feature_frame(
        records, train_indices=train_idx, include_date_period=False
    )
    df_b, bin_spec_b = build_split_isolated_feature_frame(
        records,
        train_indices=train_idx,
        include_date_period=True,
        n_date_periods=n_date_periods,
    )
    assert bin_spec_b is not None

    feat_cols_a = RANDOM_SPLIT_NUMERIC_FEATURES + RANDOM_SPLIT_CATEGORICAL_FEATURES_NO_DATE
    feat_cols_b = RANDOM_SPLIT_NUMERIC_FEATURES + RANDOM_SPLIT_CATEGORICAL_FEATURES_WITH_DATE

    # 4. Fit & select models strictly on Training + Validation sets (NO test set access!)
    exp_configs = {
        "A_no_date": {
            "df": df_a,
            "feature_cols": feat_cols_a,
            "cat_cols": RANDOM_SPLIT_CATEGORICAL_FEATURES_NO_DATE,
            "date_bins": None,
        },
        "B_with_date_period": {
            "df": df_b,
            "feature_cols": feat_cols_b,
            "cat_cols": RANDOM_SPLIT_CATEGORICAL_FEATURES_WITH_DATE,
            "date_bins": bin_spec_b,
        },
    }

    selected_pipelines: dict[tuple[str, str, str], dict[str, Any]] = {}
    val_stage_results: dict[str, dict[str, Any]] = {}

    for exp_name, cfg in exp_configs.items():
        df_exp = cfg["df"]
        f_cols = cfg["feature_cols"]
        c_cols = cfg["cat_cols"]

        X_tr = df_exp.iloc[train_idx][f_cols]
        X_va = df_exp.iloc[val_idx][f_cols]
        sp_tr = df_exp.iloc[train_idx]["spend_usd"].to_numpy(dtype=float)
        sp_va = df_exp.iloc[val_idx]["spend_usd"].to_numpy(dtype=float)

        val_stage_results[exp_name] = {}
        for target_col, target_kind in (
            ("confirmed_outcomes", "outcomes"),
            ("outcomes_per_usd", "rate"),
        ):
            y_tr = df_exp.iloc[train_idx][target_col].to_numpy(dtype=float)
            y_va = df_exp.iloc[val_idx][target_col].to_numpy(dtype=float)

            family_summaries: dict[str, Any] = {}
            best_family: str | None = None
            best_family_val_mae = float("inf")

            for family, candidates in _make_candidate_configs(target_kind).items():
                best_cfg_name: str | None = None
                best_cfg_pipe: Pipeline | None = None
                best_cfg_val_mae = float("inf")
                best_cfg_train_metrics: dict[str, Any] = {}
                best_cfg_val_metrics: dict[str, Any] = {}
                candidate_trials: list[dict[str, Any]] = []

                for cfg_name, estimator, needs_dense in candidates:
                    pipe = Pipeline(
                        [
                            (
                                "preprocess",
                                build_preprocessor(
                                    dense_output=needs_dense,
                                    numeric_cols=RANDOM_SPLIT_NUMERIC_FEATURES,
                                    categorical_cols=c_cols,
                                ),
                            ),
                            ("model", estimator),
                        ]
                    )
                    pipe.fit(X_tr, y_tr)
                    tr_m = compute_regression_metrics(
                        y_tr, pipe.predict(X_tr), spend_usd=sp_tr, target_kind=target_kind
                    )
                    va_m = compute_regression_metrics(
                        y_va, pipe.predict(X_va), spend_usd=sp_va, target_kind=target_kind
                    )
                    candidate_trials.append(
                        {"config": cfg_name, "train_mae": tr_m["mae"], "val_mae": va_m["mae"], "val_r2": va_m["r2"]}
                    )
                    if va_m["mae"] < best_cfg_val_mae:
                        best_cfg_val_mae = va_m["mae"]
                        best_cfg_name = cfg_name
                        best_cfg_pipe = pipe
                        best_cfg_train_metrics = tr_m
                        best_cfg_val_metrics = va_m

                assert best_cfg_pipe is not None and best_cfg_name is not None
                family_summaries[family] = {
                    "selected_config": best_cfg_name,
                    "trials": candidate_trials,
                    "train": best_cfg_train_metrics,
                    "val": best_cfg_val_metrics,
                }
                selected_pipelines[(exp_name, target_kind, family)] = {
                    "config": best_cfg_name,
                    "pipeline": best_cfg_pipe,
                    "val_metrics": best_cfg_val_metrics,
                }
                if best_cfg_val_mae < best_family_val_mae:
                    best_family_val_mae = best_cfg_val_mae
                    best_family = family

            val_stage_results[exp_name][target_kind] = {
                "target_column": target_col,
                "best_family_on_val": best_family,
                "families": family_summaries,
            }

    selection_protocol_log = {
        "selected_using_split": "validation_only",
        "test_used_in_fit": False,
        "test_used_in_tuning": False,
        "retrained_on_val_or_test": False,
        "selected_models_by_val": {
            exp_name: {
                tk: val_stage_results[exp_name][tk]["best_family_on_val"]
                for tk in ("outcomes", "rate")
            }
            for exp_name in exp_configs
        },
    }

    # 5. MANDATORY LEAKAGE AUDIT BEFORE ANY FINAL TEST EVALUATION
    leakage_audit_report = run_mandatory_leakage_audit(
        records=records,
        train_idx=train_idx,
        val_idx=val_idx,
        test_idx=test_idx,
        df_a=df_a,
        df_b=df_b,
        feature_cols_a=feat_cols_a,
        feature_cols_b=feat_cols_b,
        bin_spec_b=bin_spec_b,
        sample_pipe_a=selected_pipelines[("A_no_date", "outcomes", "random_forest")]["pipeline"],
        sample_pipe_b=selected_pipelines[("B_with_date_period", "outcomes", "random_forest")][
            "pipeline"
        ],
        numeric_features=RANDOM_SPLIT_NUMERIC_FEATURES,
        categorical_features_a=RANDOM_SPLIT_CATEGORICAL_FEATURES_NO_DATE,
        categorical_features_b=RANDOM_SPLIT_CATEGORICAL_FEATURES_WITH_DATE,
        selection_protocol_log=selection_protocol_log,
    )

    # 6. FINAL TEST EVALUATION (executed ONLY after all 10 leakage checks pass)
    final_test_results: dict[str, dict[str, Any]] = {}
    prediction_rows_for_csv: list[dict[str, Any]] = []

    for exp_name, cfg in exp_configs.items():
        df_exp = cfg["df"]
        f_cols = cfg["feature_cols"]
        test_df = df_exp.iloc[test_idx]
        X_te = test_df[f_cols]
        sp_te = test_df["spend_usd"].to_numpy(dtype=float)

        final_test_results[exp_name] = {}
        for target_col, target_kind in (
            ("confirmed_outcomes", "outcomes"),
            ("outcomes_per_usd", "rate"),
        ):
            y_te = test_df[target_col].to_numpy(dtype=float)
            dummy_pipe = selected_pipelines[(exp_name, target_kind, "dummy_baseline")]["pipeline"]
            dummy_pred = np.clip(dummy_pipe.predict(X_te), 0.0, None)
            dummy_metrics = compute_regression_metrics(
                y_te, dummy_pred, spend_usd=sp_te, target_kind=target_kind
            )

            family_test_out: dict[str, Any] = {}
            for family in ("dummy_baseline", "random_forest", "hist_gradient_boosting", "svr"):
                entry = selected_pipelines[(exp_name, target_kind, family)]
                pipe = entry["pipeline"]
                y_pred = np.clip(pipe.predict(X_te), 0.0, None)
                te_m = compute_regression_metrics(
                    y_te, y_pred, spend_usd=sp_te, target_kind=target_kind
                )
                mae_impr_pct = round(
                    ((dummy_metrics["mae"] - te_m["mae"]) / dummy_metrics["mae"]) * 100.0, 2
                )
                rmse_impr_pct = round(
                    ((dummy_metrics["rmse"] - te_m["rmse"]) / dummy_metrics["rmse"]) * 100.0, 2
                )

                # Per-record test errors & largest errors
                row_errors = []
                for pos, (_, row_meta) in enumerate(test_df.iterrows()):
                    actual_v = float(y_te[pos])
                    pred_v = float(y_pred[pos])
                    err_v = actual_v - pred_v
                    abs_err_v = abs(err_v)
                    row_errors.append(
                        {
                            "delivery_id": row_meta["delivery_id"],
                            "campaign_id": row_meta["campaign_id"],
                            "ad_id": row_meta["ad_id"],
                            "delivery_date": row_meta["delivery_date"],
                            "spend_usd": float(row_meta["spend_usd"]),
                            "actual": round(actual_v, 4),
                            "predicted": round(pred_v, 4),
                            "error": round(err_v, 4),
                            "abs_error": round(abs_err_v, 4),
                        }
                    )
                    prediction_rows_for_csv.append(
                        {
                            "experiment": exp_name,
                            "target": target_col,
                            "model_family": family,
                            "config": entry["config"],
                            "delivery_id": row_meta["delivery_id"],
                            "split_group_id": row_meta["split_group_id"],
                            "campaign_id": row_meta["campaign_id"],
                            "ad_id": row_meta["ad_id"],
                            "scope_id": row_meta["scope_id"],
                            "delivery_date": row_meta["delivery_date"],
                            "date_period": (
                                row_meta["date_period"]
                                if "date_period" in row_meta
                                else "N/A"
                            ),
                            "spend_usd": float(row_meta["spend_usd"]),
                            "prior_ad_deliveries": int(row_meta["prior_ad_deliveries"]),
                            "prior_camp_deliveries": int(row_meta["prior_camp_deliveries"]),
                            "actual": round(actual_v, 4),
                            "predicted": round(pred_v, 4),
                            "error": round(err_v, 4),
                            "abs_error": round(abs_err_v, 4),
                        }
                    )

                largest_errors = sorted(row_errors, key=lambda x: x["abs_error"], reverse=True)[:8]

                # Campaign-level test error breakdown to assess cross-campaign reliability
                camp_err_buckets: dict[str, list[float]] = {}
                for re_item in row_errors:
                    camp_err_buckets.setdefault(re_item["campaign_id"], []).append(
                        re_item["abs_error"]
                    )
                per_campaign_mae = {
                    cid: {"n": len(vals), "mae": round(float(np.mean(vals)), 4)}
                    for cid, vals in sorted(camp_err_buckets.items())
                }

                family_test_out[family] = {
                    "selected_config": entry["config"],
                    "train": val_stage_results[exp_name][target_kind]["families"][family]["train"],
                    "val": val_stage_results[exp_name][target_kind]["families"][family]["val"],
                    "test": te_m,
                    "vs_dummy_test": {
                        "mae_improvement_pct": mae_impr_pct,
                        "rmse_improvement_pct": rmse_impr_pct,
                    },
                    "test_residuals": _residual_summary(y_te, y_pred),
                    "largest_test_errors": largest_errors,
                    "per_campaign_test_mae": per_campaign_mae,
                }

            val_winner = val_stage_results[exp_name][target_kind]["best_family_on_val"]
            final_test_results[exp_name][target_kind] = {
                "target_column": target_col,
                "selected_on_val": val_winner,
                "models": family_test_out,
            }

    # Save CSV of individual final-test actual vs predicted records
    csv_path = EVAL_DIR / "ml_final_test_predictions.csv"
    csv_cols = [
        "experiment",
        "target",
        "model_family",
        "config",
        "delivery_id",
        "split_group_id",
        "campaign_id",
        "ad_id",
        "scope_id",
        "delivery_date",
        "date_period",
        "spend_usd",
        "prior_ad_deliveries",
        "prior_camp_deliveries",
        "actual",
        "predicted",
        "error",
        "abs_error",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_cols, lineterminator="\n")
        writer.writeheader()
        writer.writerows(prediction_rows_for_csv)

    # Save validation-selected models (trained strictly on train_idx, NEVER retrained on test_idx!)
    best_exp_for_out = min(
        ("A_no_date", "B_with_date_period"),
        key=lambda e: val_stage_results[e]["confirmed_outcomes"]["families"][
            val_stage_results[e]["confirmed_outcomes"]["best_family_on_val"]
        ]["val"]["mae"],
    ) if "confirmed_outcomes" in val_stage_results["A_no_date"] else min(
        ("A_no_date", "B_with_date_period"),
        key=lambda e: val_stage_results[e]["outcomes"]["families"][
            val_stage_results[e]["outcomes"]["best_family_on_val"]
        ]["val"]["mae"],
    )
    best_exp_for_rate = min(
        ("A_no_date", "B_with_date_period"),
        key=lambda e: val_stage_results[e]["rate"]["families"][
            val_stage_results[e]["rate"]["best_family_on_val"]
        ]["val"]["mae"],
    )
    best_out_family = val_stage_results[best_exp_for_out]["outcomes"]["best_family_on_val"]
    best_rate_family = val_stage_results[best_exp_for_rate]["rate"]["best_family_on_val"]

    out_entry = selected_pipelines[(best_exp_for_out, "outcomes", best_out_family)]
    rate_entry = selected_pipelines[(best_exp_for_rate, "rate", best_rate_family)]

    out_model_path = MODEL_DIR / "outcomes_model.joblib"
    rate_model_path = MODEL_DIR / "rate_model.joblib"
    joblib.dump(out_entry["pipeline"], out_model_path)
    joblib.dump(rate_entry["pipeline"], rate_model_path)

    out_test_stats = final_test_results[best_exp_for_out]["outcomes"]["models"][best_out_family]
    rate_test_stats = final_test_results[best_exp_for_rate]["rate"]["models"][best_rate_family]

    metadata = {
        "model_version": "2.0.0-zero-leakage",
        "split_protocol": "grouped_random_70_15_15",
        "random_seed": seed,
        "training_rows": split_meta["train_count"],
        "validation_rows": split_meta["val_count"],
        "test_rows": split_meta["test_count"],
        "training_campaigns": int(df_a.iloc[train_idx]["campaign_id"].nunique()),
        "training_date_range": {
            "min_delivery_date": min(records[int(i)]["delivery_date"] for i in train_idx),
            "max_delivery_date": max(records[int(i)]["delivery_date"] for i in train_idx),
        },
        "outcomes_model": {
            "experiment": best_exp_for_out,
            "algorithm": best_out_family,
            "config": out_entry["config"],
            "artifact": out_model_path.name,
            "feature_columns": exp_configs[best_exp_for_out]["feature_cols"],
            "date_bins": exp_configs[best_exp_for_out]["date_bins"],
            "val_metrics": out_entry["val_metrics"],
            "test_metrics": out_test_stats["test"],
            "residual_p10": out_test_stats["test_residuals"]["p10"],
            "residual_p90": out_test_stats["test_residuals"]["p90"],
            "residual_abs_p90": out_test_stats["test_residuals"]["abs_p90"],
        },
        "rate_model": {
            "experiment": best_exp_for_rate,
            "algorithm": best_rate_family,
            "config": rate_entry["config"],
            "artifact": rate_model_path.name,
            "feature_columns": exp_configs[best_exp_for_rate]["feature_cols"],
            "date_bins": exp_configs[best_exp_for_rate]["date_bins"],
            "val_metrics": rate_entry["val_metrics"],
            "test_metrics": rate_test_stats["test"],
            "residual_p10": rate_test_stats["test_residuals"]["p10"],
            "residual_p90": rate_test_stats["test_residuals"]["p90"],
            "residual_abs_p90": rate_test_stats["test_residuals"]["abs_p90"],
        },
    }
    (MODEL_DIR / "model_metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8", newline="\n"
    )

    results_bundle = {
        "experiment_version": "2.0.0-zero-leakage",
        "data_audit": audit,
        "build_stats": build_stats,
        "near_duplicate_group_stats": group_stats,
        "split_metadata": split_meta,
        "feature_sets": {
            "numeric_features": RANDOM_SPLIT_NUMERIC_FEATURES,
            "experiment_A_categorical": RANDOM_SPLIT_CATEGORICAL_FEATURES_NO_DATE,
            "experiment_B_categorical": RANDOM_SPLIT_CATEGORICAL_FEATURES_WITH_DATE,
            "experiment_A_feature_count": len(feat_cols_a),
            "experiment_B_feature_count": len(feat_cols_b),
            "date_period_bins_train_only": bin_spec_b,
        },
        "selection_protocol": selection_protocol_log,
        "leakage_audit": leakage_audit_report,
        "experiments": final_test_results,
        "final_test_predictions_csv": str(csv_path.relative_to(REPO_ROOT_ML).as_posix()),
        "saved_metadata": metadata,
    }
    (EVAL_DIR / "ml_experiment_results.json").write_text(
        json.dumps(results_bundle, indent=2), encoding="utf-8", newline="\n"
    )
    return results_bundle


REPO_ROOT_ML = Path(__file__).resolve().parent.parent.parent


if __name__ == "__main__":
    bundle = run_zero_leakage_experiment(seed=42, n_date_periods=8)
    print(
        json.dumps(
            {
                "split": {
                    "seed": bundle["split_metadata"]["seed"],
                    "train": bundle["split_metadata"]["train_count"],
                    "val": bundle["split_metadata"]["val_count"],
                    "test": bundle["split_metadata"]["test_count"],
                },
                "leakage_audit_passed": bundle["leakage_audit"]["all_checks_passed"],
                "leakage_checks_count": bundle["leakage_audit"]["checks_count"],
                "A_outcomes_test": {
                    k: v["test"]
                    for k, v in bundle["experiments"]["A_no_date"]["outcomes"]["models"].items()
                },
                "B_outcomes_test": {
                    k: v["test"]
                    for k, v in bundle["experiments"]["B_with_date_period"]["outcomes"][
                        "models"
                    ].items()
                },
                "A_rate_test": {
                    k: v["test"]
                    for k, v in bundle["experiments"]["A_no_date"]["rate"]["models"].items()
                },
                "B_rate_test": {
                    k: v["test"]
                    for k, v in bundle["experiments"]["B_with_date_period"]["rate"]["models"].items()
                },
            },
            indent=2,
        )
    )
