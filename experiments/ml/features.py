"""Leak-free temporal feature engineering for ad/scope outcome prediction."""

from __future__ import annotations

from datetime import date
import math
from typing import Any, Sequence

import pandas as pd


NUMERIC_FEATURES: list[str] = [
    "spend_usd",
    "log_spend_usd",
    "eligible",
    "has_scope_cap",
    "scope_max_spend_usd",
    "ad_copy_len",
    "has_ad_copy",
    "has_cta",
    "media_count",
    "prior_ad_deliveries",
    "prior_ad_spend_sum",
    "prior_ad_outcomes_sum",
    "prior_ad_outcomes_per_usd",
    "prior_ad_last_outcomes_per_usd",
    "prior_ad_ctr",
    "prior_ad_cvr",
    "prior_ad_cpc",
    "prior_ad_avg_spend",
    "prior_ad_secondary_rate",
    "days_since_last_ad_delivery",
    "prior_ad_region_deliveries",
    "prior_ad_region_outcomes_per_usd",
    "prior_ad_region_cvr",
    "prior_camp_deliveries",
    "prior_camp_spend_sum",
    "prior_camp_outcomes_sum",
    "prior_camp_outcomes_per_usd",
    "prior_camp_ctr",
    "prior_camp_cvr",
    "prior_camp_secondary_rate",
    "prior_channel_deliveries",
    "prior_channel_outcomes_per_usd",
    "expected_outcomes_from_ad_prior",
    "expected_outcomes_from_camp_prior",
]

CATEGORICAL_FEATURES: list[str] = [
    "creative_format",
    "platform",
    "channel",
    "device",
    "os",
    "age_band",
    "country",
    "cta_label",
    "language",
]

RANDOM_SPLIT_NUMERIC_FEATURES: list[str] = [
    c for c in NUMERIC_FEATURES if c != "days_since_last_ad_delivery"
]
RANDOM_SPLIT_CATEGORICAL_FEATURES_NO_DATE: list[str] = list(CATEGORICAL_FEATURES)
RANDOM_SPLIT_CATEGORICAL_FEATURES_WITH_DATE: list[str] = list(CATEGORICAL_FEATURES) + [
    "date_period"
]

FEATURE_DOCUMENTATION: dict[str, str] = {
    "spend_usd": "Planned spend in USD for the target delivery/booking.",
    "log_spend_usd": "log1p(spend_usd) to capture sublinear spend scaling.",
    "eligible": "Scope eligibility indicator (1=eligible, 0=ineligible).",
    "has_scope_cap": "1 if scope_max_spend_usd is set, else 0.",
    "scope_max_spend_usd": "Scope spend limit in USD (nullable).",
    "ad_copy_len": "Character length of ad_copy (0 if NULL).",
    "has_ad_copy": "1 if ad_copy is non-empty, else 0.",
    "has_cta": "1 if cta is non-empty, else 0.",
    "media_count": "Number of attached creative assets (split across multi-line media_path).",
    "prior_ad_*": "Aggregated spend, outcomes, CTR, CVR, CPC, and settled secondary rate for the same ad_id from deliveries with delivery_date < cutoff and outcome_reported_on < cutoff.",
    "prior_ad_region_*": "Aggregated prior settled performance for the same (ad_id, region) strictly before cutoff.",
    "prior_camp_*": "Aggregated prior settled performance across the same campaign_id strictly before cutoff.",
    "prior_channel_*": "Aggregated prior settled efficiency across the same delivery channel strictly before cutoff.",
    "expected_outcomes_from_ad_prior": "spend_usd * prior_ad_outcomes_per_usd (domain-scaled prior expectation; NULL if no prior ad history).",
    "expected_outcomes_from_camp_prior": "spend_usd * prior_camp_outcomes_per_usd (domain-scaled prior expectation; NULL if no prior campaign history).",
    "categorical_scope_and_creative": "creative_format, platform, channel, device, os, age_band, country, cta_label, language.",
}


def _agg_history(
    rows: Sequence[dict[str, Any]],
    cutoff_str: str,
    inclusive: bool,
) -> dict[str, Any]:
    """Summarize prior delivery rows respecting cutoff on secondary_reported_on."""
    n = len(rows)
    if n == 0:
        return {
            "count": 0,
            "spend_sum": 0.0,
            "outcomes_sum": 0,
            "outcomes_per_usd": None,
            "last_outcomes_per_usd": None,
            "ctr": None,
            "cvr": None,
            "cpc": None,
            "avg_spend": None,
            "secondary_rate": None,
            "last_delivery_date": None,
        }

    spend_sum = sum(r["spend_usd"] for r in rows)
    outcomes_sum = sum(r["confirmed_outcomes"] for r in rows)
    impr_sum = sum(r["impressions"] for r in rows)
    clicks_sum = sum(r["clicks"] for r in rows)
    last_row = max(rows, key=lambda r: (r["delivery_date"], r["delivery_id"]))

    sec_vals = []
    for r in rows:
        s_rep = r.get("secondary_reported_on")
        s_rate = r.get("secondary_rate")
        if s_rate is not None and s_rep is not None:
            if (s_rep <= cutoff_str) if inclusive else (s_rep < cutoff_str):
                sec_vals.append(s_rate)

    return {
        "count": n,
        "spend_sum": round(spend_sum, 4),
        "outcomes_sum": outcomes_sum,
        "outcomes_per_usd": (outcomes_sum / spend_sum) if spend_sum > 0 else None,
        "last_outcomes_per_usd": last_row["outcomes_per_usd"],
        "ctr": (clicks_sum / impr_sum) if impr_sum > 0 else None,
        "cvr": (outcomes_sum / clicks_sum) if clicks_sum > 0 else None,
        "cpc": (spend_sum / clicks_sum) if clicks_sum > 0 else None,
        "avg_spend": spend_sum / n,
        "secondary_rate": (sum(sec_vals) / len(sec_vals)) if sec_vals else None,
        "last_delivery_date": last_row["delivery_date"],
    }


def compute_point_in_time_features(
    target: dict[str, Any],
    history_pool: Sequence[dict[str, Any]],
    cutoff_date: str,
    inclusive_cutoff: bool = False,
) -> dict[str, Any]:
    """Compute leak-free features for a single target booking using only history visible at cutoff_date."""
    if inclusive_cutoff:
        visible = [
            h
            for h in history_pool
            if h["delivery_date"] <= cutoff_date and h["outcome_reported_on"] <= cutoff_date
        ]
    else:
        visible = [
            h
            for h in history_pool
            if h["delivery_date"] < cutoff_date and h["outcome_reported_on"] < cutoff_date
        ]

    ad_hist = _agg_history(
        [h for h in visible if h["ad_id"] == target["ad_id"]],
        cutoff_date,
        inclusive=inclusive_cutoff,
    )
    ad_reg_hist = _agg_history(
        [
            h
            for h in visible
            if h["ad_id"] == target["ad_id"] and h.get("region") == target.get("region")
        ],
        cutoff_date,
        inclusive=inclusive_cutoff,
    )
    camp_hist = _agg_history(
        [h for h in visible if h["campaign_id"] == target["campaign_id"]],
        cutoff_date,
        inclusive=inclusive_cutoff,
    )
    chan_hist = _agg_history(
        [h for h in visible if h["channel"] == target["channel"]],
        cutoff_date,
        inclusive=inclusive_cutoff,
    )

    spend = float(target["spend_usd"])
    days_since_last: float | None = None
    if ad_hist["last_delivery_date"] is not None:
        days_since_last = float(
            (date.fromisoformat(cutoff_date) - date.fromisoformat(ad_hist["last_delivery_date"])).days
        )

    ad_opd = ad_hist["outcomes_per_usd"]
    camp_opd = camp_hist["outcomes_per_usd"]

    return {
        # Identifiers / metadata (not passed to model X directly)
        "delivery_id": target.get("delivery_id"),
        "scope_id": target.get("scope_id"),
        "case_id": target.get("case_id"),
        "campaign_id": target.get("campaign_id"),
        "ad_id": target.get("ad_id"),
        "delivery_date": target.get("delivery_date", cutoff_date),
        "confirmed_outcomes": target.get("confirmed_outcomes"),
        "outcomes_per_usd": target.get("outcomes_per_usd"),
        # Numeric features
        "spend_usd": spend,
        "log_spend_usd": math.log1p(spend),
        "eligible": 1 if target.get("eligible") == 1 else 0,
        "has_scope_cap": 1 if target.get("scope_max_spend_usd") is not None else 0,
        "scope_max_spend_usd": target.get("scope_max_spend_usd"),
        "ad_copy_len": target.get("ad_copy_len", 0),
        "has_ad_copy": target.get("has_ad_copy", 0),
        "has_cta": target.get("has_cta", 0),
        "media_count": target.get("media_count", 0),
        "prior_ad_deliveries": ad_hist["count"],
        "prior_ad_spend_sum": ad_hist["spend_sum"],
        "prior_ad_outcomes_sum": ad_hist["outcomes_sum"],
        "prior_ad_outcomes_per_usd": ad_opd,
        "prior_ad_last_outcomes_per_usd": ad_hist["last_outcomes_per_usd"],
        "prior_ad_ctr": ad_hist["ctr"],
        "prior_ad_cvr": ad_hist["cvr"],
        "prior_ad_cpc": ad_hist["cpc"],
        "prior_ad_avg_spend": ad_hist["avg_spend"],
        "prior_ad_secondary_rate": ad_hist["secondary_rate"],
        "days_since_last_ad_delivery": days_since_last,
        "prior_ad_region_deliveries": ad_reg_hist["count"],
        "prior_ad_region_outcomes_per_usd": ad_reg_hist["outcomes_per_usd"],
        "prior_ad_region_cvr": ad_reg_hist["cvr"],
        "prior_camp_deliveries": camp_hist["count"],
        "prior_camp_spend_sum": camp_hist["spend_sum"],
        "prior_camp_outcomes_sum": camp_hist["outcomes_sum"],
        "prior_camp_outcomes_per_usd": camp_opd,
        "prior_camp_ctr": camp_hist["ctr"],
        "prior_camp_cvr": camp_hist["cvr"],
        "prior_camp_secondary_rate": camp_hist["secondary_rate"],
        "prior_channel_deliveries": chan_hist["count"],
        "prior_channel_outcomes_per_usd": chan_hist["outcomes_per_usd"],
        "expected_outcomes_from_ad_prior": (spend * ad_opd) if ad_opd is not None else None,
        "expected_outcomes_from_camp_prior": (spend * camp_opd) if camp_opd is not None else None,
        # Categorical features
        "creative_format": target.get("creative_format") or "__missing__",
        "platform": target.get("platform") or "__missing__",
        "channel": target.get("channel") or "__missing__",
        "device": target.get("device") or "__missing__",
        "os": target.get("os") or "__missing__",
        "age_band": target.get("age_band") or "__missing__",
        "country": target.get("country") or "__missing__",
        "cta_label": target.get("cta_label") or "__none__",
        "language": target.get("language") or "__missing__",
    }


def build_temporal_feature_frame(records: Sequence[dict[str, Any]]) -> pd.DataFrame:
    """Build point-in-time DataFrame where every row uses strictly earlier settled records."""
    sorted_records = sorted(records, key=lambda r: (r["delivery_date"], r["delivery_id"]))
    rows = [
        compute_point_in_time_features(
            target=r,
            history_pool=sorted_records,
            cutoff_date=r["delivery_date"],
            inclusive_cutoff=False,
        )
        for r in sorted_records
    ]
    return pd.DataFrame(rows)


def compute_date_period_bins(
    train_dates: Sequence[str],
    n_periods: int = 8,
) -> dict[str, Any]:
    """Compute equal-width date-period intervals exclusively from training delivery dates."""
    valid_dates = sorted(date.fromisoformat(d) for d in train_dates if d)
    if not valid_dates:
        raise ValueError("Cannot compute date-period bins from empty training dates.")
    min_d = valid_dates[0]
    max_d = valid_dates[-1]
    total_days = max(1, (max_d - min_d).days + 1)

    intervals: list[dict[str, Any]] = []
    for k in range(n_periods):
        start_offset = (k * total_days) // n_periods
        end_offset = ((k + 1) * total_days) // n_periods
        start_d = date.fromordinal(min_d.toordinal() + start_offset)
        end_d_incl = date.fromordinal(min_d.toordinal() + max(start_offset, end_offset - 1))
        intervals.append(
            {
                "label": f"period_{k:02d}",
                "start_ordinal": min_d.toordinal() + start_offset,
                "end_ordinal_exclusive": min_d.toordinal() + end_offset,
                "start_date": start_d.isoformat(),
                "end_date_inclusive": end_d_incl.isoformat(),
            }
        )

    return {
        "n_periods": n_periods,
        "train_min_date": min_d.isoformat(),
        "train_max_date": max_d.isoformat(),
        "total_span_days": total_days,
        "intervals": intervals,
    }


def assign_date_period_label(
    delivery_date: str | None,
    bin_spec: dict[str, Any],
) -> str:
    """Map a delivery_date onto training-fitted intervals safely handling out-of-range/missing."""
    if not delivery_date:
        return "__missing__"
    ord_val = date.fromisoformat(delivery_date).toordinal()
    for iv in bin_spec["intervals"]:
        if iv["start_ordinal"] <= ord_val < iv["end_ordinal_exclusive"]:
            return iv["label"]
    return "__out_of_range__"


def build_split_isolated_feature_frame(
    records: Sequence[dict[str, Any]],
    train_indices: Sequence[int],
    include_date_period: bool = False,
    n_date_periods: int = 8,
) -> tuple[pd.DataFrame, dict[str, Any] | None]:
    """Build features using ONLY train_indices as the historical pool (zero val/test leakage).

    Every record r (train, val, or test) computes prior_* statistics strictly from
    training-set deliveries with delivery_date < r.delivery_date and outcome_reported_on < r.delivery_date.
    Date-period bins (when enabled) are fitted strictly on training delivery_date values.
    """
    train_idx_set = set(train_indices)
    train_history_pool = [records[i] for i in sorted(train_idx_set)]

    rows = []
    for idx, r in enumerate(records):
        feat = compute_point_in_time_features(
            target=r,
            history_pool=train_history_pool,
            cutoff_date=r["delivery_date"],
            inclusive_cutoff=False,
        )
        feat["record_index"] = idx
        feat["split_group_id"] = r.get("split_group_id")
        rows.append(feat)

    df = pd.DataFrame(rows)
    bin_spec: dict[str, Any] | None = None
    if include_date_period:
        train_dates = [records[i]["delivery_date"] for i in sorted(train_idx_set)]
        bin_spec = compute_date_period_bins(train_dates, n_periods=n_date_periods)
        df["date_period"] = [
            assign_date_period_label(d, bin_spec) for d in df["delivery_date"].tolist()
        ]
    return df, bin_spec
