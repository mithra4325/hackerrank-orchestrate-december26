"""Cutoff-safe inference interface for ad/scope outcome estimation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from .data_builder import build_delivery_dataset, readonly_connections
from .features import (
    FEATURE_DOCUMENTATION,
    assign_date_period_label,
    compute_point_in_time_features,
)


MODEL_DIR = Path(__file__).resolve().parent / "model"
_MODEL_CACHE: dict[str, Any] = {}


def _load_artifacts() -> tuple[Any, Any, dict[str, Any]]:
    """Load persisted sklearn pipelines and metadata once."""
    if "loaded" not in _MODEL_CACHE:
        meta_path = MODEL_DIR / "model_metadata.json"
        if not meta_path.exists():
            raise FileNotFoundError(
                f"Trained ML metadata not found at {meta_path}. Run `python -m code.ml.train` first."
            )
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        out_pipe = joblib.load(MODEL_DIR / metadata["outcomes_model"]["artifact"])
        rate_pipe = joblib.load(MODEL_DIR / metadata["rate_model"]["artifact"])
        _MODEL_CACHE["loaded"] = (out_pipe, rate_pipe, metadata)
    return _MODEL_CACHE["loaded"]


def _parse_media_paths(media_path: str | None) -> list[str]:
    if not media_path:
        return []
    return [line.strip() for line in media_path.splitlines() if line.strip()]


def _infer_creative_format(media_paths: list[str]) -> str:
    if not media_paths:
        return "text_only"
    exts = [Path(p).suffix.lower() for p in media_paths]
    if len(media_paths) > 1 and all(e in (".jpg", ".jpeg", ".png", ".webp") for e in exts):
        return "carousel_images"
    if len(media_paths) == 1 and exts[0] in (".jpg", ".jpeg", ".png", ".webp"):
        return "single_image"
    if len(media_paths) == 1 and exts[0] in (".mp4", ".mov", ".webm"):
        return "video"
    return "mixed_media"


def predict_ad_scope_performance(
    ad_id: str,
    scope_id: str,
    as_of: str,
    proposed_spend_usd: float | None = None,
) -> dict[str, Any]:
    """Estimate expected confirmed outcomes and efficiency for (ad_id, scope_id) at as_of.

    Strictly uses historical evidence with delivery_date <= as_of and outcome_reports.reported_on <= as_of.
    Returns estimates and uncertainty metadata; never overrides deterministic allocation constraints.
    """
    out_pipe, rate_pipe, metadata = _load_artifacts()

    with readonly_connections() as conns:
        ad_row = conns["ads"].execute("SELECT * FROM ads WHERE ad_id = ?", (ad_id,)).fetchone()
        if ad_row is None:
            return {"error": f"Unknown ad_id: {ad_id}", "ad_id": ad_id, "scope_id": scope_id}
        ad = dict(ad_row)
        if ad["ad_source"] != "campaign":
            return {
                "error": f"Peer ad {ad_id} cannot be predicted for client allocation.",
                "ad_id": ad_id,
                "scope_id": scope_id,
                "ad_source": ad["ad_source"],
            }

        scope_row = conns["case_scopes"].execute(
            "SELECT * FROM case_scopes WHERE scope_id = ?",
            (scope_id,),
        ).fetchone()
        if scope_row is None:
            return {"error": f"Unknown scope_id: {scope_id}", "ad_id": ad_id, "scope_id": scope_id}
        scope = dict(scope_row)

    # Determine proposed spend cleanly
    spend_to_eval = proposed_spend_usd
    if spend_to_eval is None:
        spend_to_eval = (
            float(scope["max_spend_usd"])
            if scope.get("max_spend_usd") is not None and float(scope["max_spend_usd"]) > 0
            else 50.0
        )
    if spend_to_eval <= 0:
        return {
            "error": "proposed_spend_usd must be positive for outcome estimation.",
            "ad_id": ad_id,
            "scope_id": scope_id,
            "proposed_spend_usd": spend_to_eval,
        }

    # Build history strictly bounded by as_of
    history_pool, _ = build_delivery_dataset(as_of_cutoff=as_of, deduplicate_clones=True)
    media_paths = _parse_media_paths(ad.get("media_path"))
    ad_copy = ad.get("ad_copy")
    cta = ad.get("cta")

    target_record = {
        "delivery_id": "__prospective__",
        "scope_id": scope_id,
        "case_id": scope.get("case_id"),
        "campaign_id": ad["campaign_id"],
        "ad_id": ad_id,
        "delivery_date": as_of,
        "spend_usd": float(spend_to_eval),
        "country": scope.get("country"),
        "region": scope.get("region"),
        "audience": scope.get("audience"),
        "platform": scope.get("platform"),
        "channel": scope.get("channel"),
        "device": scope.get("device"),
        "os": scope.get("os"),
        "language": scope.get("language"),
        "age_band": scope.get("age_band"),
        "eligible": scope.get("eligible"),
        "scope_max_spend_usd": scope.get("max_spend_usd"),
        "creative_format": _infer_creative_format(media_paths),
        "media_count": len(media_paths),
        "ad_copy_len": len(ad_copy) if ad_copy else 0,
        "has_ad_copy": 1 if ad_copy else 0,
        "has_cta": 1 if cta else 0,
        "cta_label": cta if cta else "__none__",
    }

    feat_row = compute_point_in_time_features(
        target=target_record,
        history_pool=history_pool,
        cutoff_date=as_of,
        inclusive_cutoff=True,
    )
    out_meta = metadata["outcomes_model"]
    rate_meta = metadata["rate_model"]
    if out_meta.get("date_bins"):
        feat_row["date_period"] = assign_date_period_label(as_of, out_meta["date_bins"])

    out_cols = out_meta.get("feature_columns") or metadata.get("feature_columns")
    rate_cols = rate_meta.get("feature_columns") or metadata.get("feature_columns")
    X_out = pd.DataFrame([feat_row])[out_cols]
    X_rate = pd.DataFrame([feat_row])[rate_cols]

    pred_outcomes = max(0.0, float(out_pipe.predict(X_out)[0]))
    pred_rate = max(0.0, float(rate_pipe.predict(X_rate)[0]))
    derived_cpo = round(float(spend_to_eval) / pred_outcomes, 2) if pred_outcomes > 0.5 else None

    low_out = max(0.0, round(pred_outcomes + out_meta["residual_p10"], 2))
    high_out = max(low_out, round(pred_outcomes + out_meta["residual_p90"], 2))

    return {
        "ad_id": ad_id,
        "scope_id": scope_id,
        "campaign_id": ad["campaign_id"],
        "scope_eligible": scope.get("eligible"),
        "prediction_cutoff": as_of,
        "proposed_spend_usd": round(float(spend_to_eval), 2),
        "predictions": {
            "predicted_confirmed_outcomes": {
                "value": round(pred_outcomes, 2),
                "unit": "count",
                "status": "projected",
                "model_id": f"outcomes_{out_meta['algorithm']}",
                "model_version": metadata["model_version"],
            },
            "predicted_outcomes_per_usd": {
                "value": round(pred_rate, 4),
                "unit": "outcomes_per_usd",
                "status": "projected",
                "model_id": f"rate_{rate_meta['algorithm']}",
                "model_version": metadata["model_version"],
            },
            "derived_cost_per_confirmed_outcome_usd": {
                "value": derived_cpo,
                "unit": "USD",
                "status": "projected" if derived_cpo is not None else "unavailable",
            },
        },
        "uncertainty": {
            "outcomes_80pct_interval": [low_out, high_out],
            "outcomes_val_mae": (out_meta.get("val_metrics") or out_meta.get("within_campaign_val_metrics", {})).get("mae"),
            "outcomes_test_mae": out_meta.get("test_metrics", {}).get("mae"),
            "rate_val_mae": (rate_meta.get("val_metrics") or rate_meta.get("within_campaign_val_metrics", {})).get("mae"),
            "rate_test_mae": rate_meta.get("test_metrics", {}).get("mae"),
        },
        "training_coverage": {
            "prior_ad_deliveries_by_cutoff": feat_row["prior_ad_deliveries"],
            "prior_ad_region_deliveries_by_cutoff": feat_row["prior_ad_region_deliveries"],
            "prior_campaign_deliveries_by_cutoff": feat_row["prior_camp_deliveries"],
            "prior_ad_outcomes_per_usd": (
                round(feat_row["prior_ad_outcomes_per_usd"], 4)
                if feat_row["prior_ad_outcomes_per_usd"] is not None
                else None
            ),
            "prior_campaign_outcomes_per_usd": (
                round(feat_row["prior_camp_outcomes_per_usd"], 4)
                if feat_row["prior_camp_outcomes_per_usd"] is not None
                else None
            ),
            "total_model_training_rows": metadata["training_rows"],
        },
        "limitations": [
            "ML predictions are statistical estimates, not confirmed historical evidence.",
            "Trained on archive deliveries ($36-$4,187 spend); extrapolate cautiously outside prior ad/region support.",
            "Does not predict secondary metric violations, eligibility, or ad-specific spending limits.",
        ],
        "feature_schema_notes": list(FEATURE_DOCUMENTATION.keys()),
    }


if __name__ == "__main__":
    # Example eligible ad/scope prediction for case_01 (ad_13 in Seattle scope_29 at 2026-06-05)
    example = predict_ad_scope_performance(
        ad_id="ad_13",
        scope_id="scope_29",
        as_of="2026-06-05",
        proposed_spend_usd=110.0,
    )
    print(json.dumps(example, indent=2))
