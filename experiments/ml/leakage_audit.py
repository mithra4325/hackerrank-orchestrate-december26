"""Independent programmatic leakage audit for the zero-leakage ML experiment."""

from __future__ import annotations

import copy
from typing import Any, Sequence

import numpy as np
import pandas as pd

from .data_builder import readonly_connections
from .features import build_split_isolated_feature_frame


FORBIDDEN_TARGET_AND_DERIVED = {
    "confirmed_outcomes",
    "outcomes_per_usd",
    "click_to_outcome_rate",
    "outcome_reported_on",
    "funnel_count",
    "funnel_reported_on",
    "secondary_rate",
    "secondary_reported_on",
}

FORBIDDEN_POST_OUTCOME_OR_BOOKING = {
    "impressions",
    "clicks",
    "interactions",
    "video_starts",
    "ctr",
    "cpc_usd",
    "prior_ad_limit_max_spend",
}

FORBIDDEN_IDENTIFIERS = {
    "delivery_id",
    "scope_id",
    "case_id",
    "campaign_id",
    "ad_id",
    "brand",
    "outcome_event",
    "split_group_id",
    "record_index",
    "delivery_date",
}


def run_mandatory_leakage_audit(
    records: Sequence[dict[str, Any]],
    train_idx: np.ndarray,
    val_idx: np.ndarray,
    test_idx: np.ndarray,
    df_a: pd.DataFrame,
    df_b: pd.DataFrame,
    feature_cols_a: Sequence[str],
    feature_cols_b: Sequence[str],
    bin_spec_b: dict[str, Any],
    sample_pipe_a: Any,
    sample_pipe_b: Any,
    numeric_features: Sequence[str],
    categorical_features_a: Sequence[str],
    categorical_features_b: Sequence[str],
    selection_protocol_log: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute 10 independent runtime checks and raise RuntimeError if any check fails."""
    checks: list[dict[str, Any]] = []

    def _record(name: str, passed: bool, details: dict[str, Any]) -> None:
        checks.append({"check": name, "passed": bool(passed), "details": details})

    # 1. Target separation & correlation sanity
    bad_t_a = sorted(set(feature_cols_a) & FORBIDDEN_TARGET_AND_DERIVED)
    bad_t_b = sorted(set(feature_cols_b) & FORBIDDEN_TARGET_AND_DERIVED)
    train_df_a = df_a.iloc[train_idx]
    max_corr = 0.0
    max_corr_col = None
    for col in numeric_features:
        s = pd.to_numeric(train_df_a[col], errors="coerce")
        if s.notna().sum() > 2 and s.std() > 0:
            c1 = abs(float(s.corr(train_df_a["confirmed_outcomes"])))
            c2 = abs(float(s.corr(train_df_a["outcomes_per_usd"])))
            if max(c1, c2) > max_corr:
                max_corr = max(c1, c2)
                max_corr_col = col
    _record(
        "1_target_separation",
        len(bad_t_a) == 0 and len(bad_t_b) == 0 and max_corr < 0.995,
        {
            "forbidden_in_A": bad_t_a,
            "forbidden_in_B": bad_t_b,
            "max_train_feature_target_corr": round(max_corr, 4),
            "max_corr_feature": max_corr_col,
        },
    )

    # 2. Post-outcome / target-delivery feature exclusion
    bad_po_a = sorted(set(feature_cols_a) & FORBIDDEN_POST_OUTCOME_OR_BOOKING)
    bad_po_b = sorted(set(feature_cols_b) & FORBIDDEN_POST_OUTCOME_OR_BOOKING)
    _record(
        "2_no_post_outcome_features",
        len(bad_po_a) == 0 and len(bad_po_b) == 0,
        {"forbidden_post_outcome_in_A": bad_po_a, "forbidden_post_outcome_in_B": bad_po_b},
    )

    # 3. Identifier exclusion
    bad_id_a = sorted(set(feature_cols_a) & FORBIDDEN_IDENTIFIERS)
    bad_id_b = sorted(set(feature_cols_b) & FORBIDDEN_IDENTIFIERS)
    _record(
        "3_no_identifier_leakage",
        len(bad_id_a) == 0 and len(bad_id_b) == 0,
        {"forbidden_ids_in_A": bad_id_a, "forbidden_ids_in_B": bad_id_b},
    )

    # 4. Peer exclusion verified directly against ads.sqlite
    with readonly_connections() as conns:
        peer_ads = {
            r["ad_id"]
            for r in conns["ads"].execute("SELECT ad_id FROM ads WHERE ad_source != 'campaign'").fetchall()
        }
    peer_in_records = [r["ad_id"] for r in records if r["ad_id"] in peer_ads]
    _record(
        "4_peer_exclusion",
        len(peer_in_records) == 0,
        {"peer_ads_in_dataset_count": len(peer_in_records)},
    )

    # 5. Split mutual exclusivity & full coverage
    s_tr, s_va, s_te = set(train_idx.tolist()), set(val_idx.tolist()), set(test_idx.tolist())
    ov_tv = len(s_tr & s_va)
    ov_tt = len(s_tr & s_te)
    ov_vt = len(s_va & s_te)
    union_n = len(s_tr | s_va | s_te)
    _record(
        "5_split_exclusivity_and_coverage",
        ov_tv == 0 and ov_tt == 0 and ov_vt == 0 and union_n == len(records),
        {
            "train_n": len(s_tr),
            "val_n": len(s_va),
            "test_n": len(s_te),
            "overlaps": {"train_val": ov_tv, "train_test": ov_tt, "val_test": ov_vt},
            "union_matches_total": union_n == len(records),
        },
    )

    # 6. Duplicate & near-duplicate isolation across splits
    split_of_idx: dict[int, str] = {}
    for i in train_idx:
        split_of_idx[int(i)] = "train"
    for i in val_idx:
        split_of_idx[int(i)] = "val"
    for i in test_idx:
        split_of_idx[int(i)] = "test"

    def _cross_split_groups(key_fn: Any) -> int:
        buckets: dict[Any, set[str]] = {}
        for idx, r in enumerate(records):
            buckets.setdefault(key_fn(r), set()).add(split_of_idx[idx])
        return sum(1 for sp_set in buckets.values() if len(sp_set) > 1)

    exact_6_dups = len(records) - len(
        {
            (
                r["ad_id"],
                r["delivery_date"],
                r["impressions"],
                r["clicks"],
                r["spend_usd"],
                r["confirmed_outcomes"],
            )
            for r in records
        }
    )
    cross_5t = _cross_split_groups(
        lambda r: (r["ad_id"], r["delivery_date"], r["impressions"], r["clicks"], r["spend_usd"])
    )
    cross_nd_ad = _cross_split_groups(
        lambda r: (r["ad_id"], r["impressions"], r["clicks"], r["spend_usd"])
    )
    cross_nd_camp = _cross_split_groups(
        lambda r: (
            r["campaign_id"],
            r["impressions"],
            r["clicks"],
            r["spend_usd"],
            r["confirmed_outcomes"],
        )
    )
    cross_grp_id = _cross_split_groups(lambda r: r["split_group_id"])
    _record(
        "6_duplicate_and_near_duplicate_isolation",
        exact_6_dups == 0
        and cross_5t == 0
        and cross_nd_ad == 0
        and cross_nd_camp == 0
        and cross_grp_id == 0,
        {
            "exact_6tuple_dups_in_dataset": exact_6_dups,
            "cross_split_5tuple": cross_5t,
            "cross_split_ad_impr_clicks_spend": cross_nd_ad,
            "cross_split_camp_impr_clicks_spend_outcomes": cross_nd_camp,
            "cross_split_group_ids": cross_grp_id,
        },
    )

    # 7. Counterfactual perturbation test: corrupt val & test targets and verify ZERO change in ANY feature!
    perturbed_records = copy.deepcopy(list(records))
    for idx in np.concatenate([val_idx, test_idx]):
        r = perturbed_records[int(idx)]
        r["confirmed_outcomes"] = 999999
        r["outcomes_per_usd"] = 9999.0
        r["secondary_rate"] = 0.9999
        r["impressions"] = 99999999
        r["clicks"] = 9999999

    df_a_pert, _ = build_split_isolated_feature_frame(
        perturbed_records, train_indices=train_idx, include_date_period=False
    )
    df_b_pert, _ = build_split_isolated_feature_frame(
        perturbed_records, train_indices=train_idx, include_date_period=True, n_date_periods=bin_spec_b["n_periods"]
    )
    a_identical = df_a[list(feature_cols_a)].equals(df_a_pert[list(feature_cols_a)])
    b_identical = df_b[list(feature_cols_b)].equals(df_b_pert[list(feature_cols_b)])
    _record(
        "7_no_val_test_target_in_features",
        a_identical and b_identical,
        {
            "experiment_A_features_invariant_to_val_test_perturbation": a_identical,
            "experiment_B_features_invariant_to_val_test_perturbation": b_identical,
        },
    )

    # 8. Preprocessing fit on training data only (verify imputer medians / scaler means match X_train alone)
    def _verify_preprocessor(pipe: Any, df: pd.DataFrame, cat_cols: Sequence[str]) -> tuple[bool, dict[str, Any]]:
        pre = pipe.named_steps["preprocess"]
        num_pipe = pre.named_transformers_["num"]
        imp = num_pipe.named_steps["imputer"]
        scaler = num_pipe.named_steps["scaler"]
        x_tr_num = df.iloc[train_idx][list(numeric_features)].to_numpy(dtype=float)
        expected_medians = np.nanmedian(x_tr_num, axis=0)
        medians_match_train = bool(np.allclose(imp.statistics_, expected_medians, equal_nan=True))
        # Also verify scaler mean on non-indicator columns matches train imputed mean
        x_tr_imp = imp.transform(x_tr_num)
        means_match_train = bool(np.allclose(scaler.mean_, np.mean(x_tr_imp, axis=0)))
        # Verify different from full-dataset mean (proving val/test weren't pooled into scaler!)
        x_all_imp = imp.transform(df[list(numeric_features)].to_numpy(dtype=float))
        differs_from_all = not bool(np.allclose(scaler.mean_, np.mean(x_all_imp, axis=0)))
        ohe = pre.named_transformers_["cat"].named_steps["encoder"]
        ohe_ok = True
        for ci, cname in enumerate(cat_cols):
            tr_vals = set(df.iloc[train_idx][cname].fillna("__missing__").astype(str).unique())
            if set(ohe.categories_[ci].tolist()) != tr_vals:
                ohe_ok = False
        return medians_match_train and means_match_train and differs_from_all and ohe_ok, {
            "medians_match_train": medians_match_train,
            "scaler_means_match_train": means_match_train,
            "scaler_differs_from_full_dataset": differs_from_all,
            "ohe_categories_train_only": ohe_ok,
        }

    pre_a_ok, pre_a_det = _verify_preprocessor(sample_pipe_a, df_a, categorical_features_a)
    pre_b_ok, pre_b_det = _verify_preprocessor(sample_pipe_b, df_b, categorical_features_b)
    _record(
        "8_preprocessing_fit_on_train_only",
        pre_a_ok and pre_b_ok,
        {"experiment_A": pre_a_det, "experiment_B": pre_b_det},
    )

    # 9. Date-period encoding isolation & Experiment A vs B diff check
    a_has_no_date = (
        "date_period" not in feature_cols_a and "days_since_last_ad_delivery" not in feature_cols_a
    )
    only_date_diff = set(feature_cols_b) - set(feature_cols_a) == {"date_period"} and set(
        feature_cols_a
    ).issubset(set(feature_cols_b))
    train_dates = [records[int(i)]["delivery_date"] for i in train_idx]
    bins_from_train = (
        bin_spec_b["train_min_date"] == min(train_dates)
        and bin_spec_b["train_max_date"] == max(train_dates)
    )
    _record(
        "9_date_period_encoding_isolation",
        a_has_no_date and only_date_diff and bins_from_train,
        {
            "experiment_A_has_zero_date_features": a_has_no_date,
            "only_difference_between_A_and_B_is_date_period": only_date_diff,
            "date_bins_fit_strictly_on_train_dates": bins_from_train,
            "train_min_date": bin_spec_b["train_min_date"],
            "train_max_date": bin_spec_b["train_max_date"],
        },
    )

    # 10. Strict test-set isolation protocol
    proto_ok = (
        selection_protocol_log is not None
        and selection_protocol_log.get("selected_using_split") == "validation_only"
        and selection_protocol_log.get("test_used_in_fit") is False
        and selection_protocol_log.get("test_used_in_tuning") is False
    )
    _record(
        "10_test_isolation_protocol",
        proto_ok,
        selection_protocol_log or {"note": "selection_protocol_log missing"},
    )

    all_passed = all(c["passed"] for c in checks)
    report = {
        "all_checks_passed": all_passed,
        "checks_count": len(checks),
        "passed_count": sum(1 for c in checks if c["passed"]),
        "checks": checks,
    }
    if not all_passed:
        failed = [c["check"] for c in checks if not c["passed"]]
        raise RuntimeError(f"Mandatory leakage audit FAILED on checks: {failed}")
    return report
