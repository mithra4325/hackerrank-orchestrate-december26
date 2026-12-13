"""Temporal and grouped validation splits plus regression evaluation metrics."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, median_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import GroupKFold


def within_campaign_temporal_split(
    df: pd.DataFrame,
    val_fraction: float = 0.2,
) -> tuple[np.ndarray, np.ndarray]:
    """Split each campaign chronologically by unique delivery_date (earliest -> train, latest -> val)."""
    train_idx: list[int] = []
    val_idx: list[int] = []
    for _, grp in df.groupby("campaign_id", sort=True):
        dates = sorted(grp["delivery_date"].unique())
        n_val_dates = max(1, int(round(len(dates) * val_fraction)))
        cutoff_date = dates[-n_val_dates]
        val_mask = grp["delivery_date"] >= cutoff_date
        train_idx.extend(grp.index[~val_mask].tolist())
        val_idx.extend(grp.index[val_mask].tolist())
    return np.array(sorted(train_idx)), np.array(sorted(val_idx))


def global_temporal_split(
    df: pd.DataFrame,
    val_fraction: float = 0.2,
) -> tuple[np.ndarray, np.ndarray, str]:
    """Chronological global split on delivery_date so no future dates enter training."""
    dates_sorted = sorted(df["delivery_date"].tolist())
    cutoff_date = dates_sorted[int((1.0 - val_fraction) * len(dates_sorted))]
    val_mask = df["delivery_date"] >= cutoff_date
    train_idx = df.index[~val_mask].to_numpy()
    val_idx = df.index[val_mask].to_numpy()
    return train_idx, val_idx, cutoff_date


def campaign_grouped_splits(
    df: pd.DataFrame,
    n_splits: int = 5,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return GroupKFold indices grouped by campaign_id."""
    gkf = GroupKFold(n_splits=n_splits)
    return list(gkf.split(df, groups=df["campaign_id"]))


def grouped_random_train_val_test_split(
    records: list[dict[str, Any]],
    group_key: str = "split_group_id",
    train_frac: float = 0.70,
    val_frac: float = 0.15,
    test_frac: float = 0.15,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """Reproducibly split records into ~70/15/15 train/val/test keeping groups intact."""
    if abs((train_frac + val_frac + test_frac) - 1.0) > 1e-6:
        raise ValueError("train_frac + val_frac + test_frac must sum to 1.0.")

    group_to_indices: dict[str, list[int]] = {}
    for idx, r in enumerate(records):
        gid = str(r[group_key])
        group_to_indices.setdefault(gid, []).append(idx)

    unique_groups = sorted(group_to_indices.keys())
    rng = np.random.default_rng(seed)
    perm_positions = rng.permutation(len(unique_groups))
    shuffled_groups = [unique_groups[i] for i in perm_positions]

    total_n = len(records)
    target_train_n = int(round(total_n * train_frac))
    target_val_n = int(round(total_n * val_frac))

    train_idx: list[int] = []
    val_idx: list[int] = []
    test_idx: list[int] = []

    for gid in shuffled_groups:
        idxs = group_to_indices[gid]
        if len(train_idx) < target_train_n:
            train_idx.extend(idxs)
        elif len(val_idx) < target_val_n:
            val_idx.extend(idxs)
        else:
            test_idx.extend(idxs)

    train_arr = np.array(sorted(train_idx), dtype=int)
    val_arr = np.array(sorted(val_idx), dtype=int)
    test_arr = np.array(sorted(test_idx), dtype=int)

    split_meta = {
        "seed": seed,
        "group_key": group_key,
        "total_records": total_n,
        "total_groups": len(unique_groups),
        "train_count": int(len(train_arr)),
        "val_count": int(len(val_arr)),
        "test_count": int(len(test_arr)),
        "train_pct": round(len(train_arr) / total_n * 100.0, 2),
        "val_pct": round(len(val_arr) / total_n * 100.0, 2),
        "test_pct": round(len(test_arr) / total_n * 100.0, 2),
        "train_delivery_ids": [records[i]["delivery_id"] for i in train_arr],
        "val_delivery_ids": [records[i]["delivery_id"] for i in val_arr],
        "test_delivery_ids": [records[i]["delivery_id"] for i in test_arr],
    }
    return train_arr, val_arr, test_arr, split_meta


def compute_regression_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    spend_usd: np.ndarray | None = None,
    target_kind: str = "outcomes",
) -> dict[str, Any]:
    """Compute MAE, RMSE, R2, MedAE, plus derived efficiency/CPO diagnostics."""
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    y_p_clipped = np.clip(y_p, 0.0, None)

    metrics: dict[str, Any] = {
        "n": int(len(y_t)),
        "mae": round(float(mean_absolute_error(y_t, y_p_clipped)), 4),
        "rmse": round(float(root_mean_squared_error(y_t, y_p_clipped)), 4),
        "medae": round(float(median_absolute_error(y_t, y_p_clipped)), 4),
        "r2": round(float(r2_score(y_t, y_p_clipped)), 4),
    }

    if spend_usd is not None and target_kind == "outcomes":
        sp = np.asarray(spend_usd, dtype=float)
        # Derived outcomes per dollar
        true_opd = y_t / sp
        pred_opd = y_p_clipped / sp
        metrics["derived_outcomes_per_usd_mae"] = round(
            float(mean_absolute_error(true_opd, pred_opd)), 4
        )
        # Derived cost per outcome only where both true and predicted outcomes > 0
        valid_cpo = (y_t > 0) & (y_p_clipped > 0.5)
        if np.any(valid_cpo):
            true_cpo = sp[valid_cpo] / y_t[valid_cpo]
            pred_cpo = sp[valid_cpo] / y_p_clipped[valid_cpo]
            metrics["derived_cpo_mae_usd"] = round(
                float(mean_absolute_error(true_cpo, pred_cpo)), 4
            )
            metrics["derived_cpo_valid_n"] = int(np.sum(valid_cpo))
    elif spend_usd is not None and target_kind == "rate":
        sp = np.asarray(spend_usd, dtype=float)
        true_out = y_t * sp
        pred_out = y_p_clipped * sp
        metrics["derived_outcomes_mae"] = round(
            float(mean_absolute_error(true_out, pred_out)), 4
        )
        metrics["derived_outcomes_rmse"] = round(
            float(root_mean_squared_error(true_out, pred_out)), 4
        )
        metrics["derived_outcomes_r2"] = round(float(r2_score(true_out, pred_out)), 4)

    return metrics
