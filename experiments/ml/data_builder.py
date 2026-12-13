"""Read-only SQLite data builder and data audit for ML experimentation."""

from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from datetime import date
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DATASET_DIR = REPO_ROOT / "dataset"

DB_FILES: dict[str, Path] = {
    "case_scopes": DATASET_DIR / "case_scopes.sqlite",
    "ad_limits": DATASET_DIR / "ad_limits.sqlite",
    "ads": DATASET_DIR / "ads.sqlite",
    "delivery_report": DATASET_DIR / "delivery_report.sqlite",
    "outcome_reports": DATASET_DIR / "outcome_reports.sqlite",
    "secondary_reports": DATASET_DIR / "secondary_reports.sqlite",
    "ab_tests": DATASET_DIR / "ab_tests.sqlite",
    "video_segment_metrics": DATASET_DIR / "video_segment_metrics.sqlite",
}


def _connect_ro(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def readonly_connections() -> Iterator[dict[str, sqlite3.Connection]]:
    """Open read-only SQLite connections to all 8 dataset databases."""
    conns = {name: _connect_ro(path) for name, path in DB_FILES.items()}
    try:
        yield conns
    finally:
        for conn in conns.values():
            conn.close()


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


def build_delivery_dataset(
    as_of_cutoff: str | None = None,
    deduplicate_clones: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build clean campaign delivery observations with settled outcome labels.

    Args:
        as_of_cutoff: Optional ISO YYYY-MM-DD upper bound. When provided, only deliveries
            with delivery_date <= as_of_cutoff and outcome/secondary/funnel/limit snapshots
            with reported_on <= as_of_cutoff are included.
        deduplicate_clones: Drop exact cloned signatures (ad_id, delivery_date, impressions,
            clicks, spend_usd, confirmed_outcomes) across distinct case_ids.

    Returns:
        (records, audit_stats)
    """
    cutoff_date = date.fromisoformat(as_of_cutoff) if as_of_cutoff else None

    with readonly_connections() as conns:
        ads = {
            r["ad_id"]: dict(r)
            for r in conns["ads"].execute("SELECT * FROM ads").fetchall()
        }
        scopes = {
            r["scope_id"]: dict(r)
            for r in conns["case_scopes"].execute("SELECT * FROM case_scopes").fetchall()
        }
        deliveries = [
            dict(r)
            for r in conns["delivery_report"]
            .execute("SELECT * FROM delivery_report ORDER BY delivery_date, delivery_id")
            .fetchall()
        ]
        outcome_rows = [
            dict(r)
            for r in conns["outcome_reports"]
            .execute("SELECT * FROM outcome_reports ORDER BY reported_on, report_id")
            .fetchall()
        ]
        secondary_rows = [
            dict(r)
            for r in conns["secondary_reports"]
            .execute("SELECT * FROM secondary_reports ORDER BY reported_on, report_id")
            .fetchall()
        ]
        ad_limit_rows = [
            dict(r)
            for r in conns["ad_limits"]
            .execute("SELECT * FROM ad_limits ORDER BY effective_on, reported_on, limit_id")
            .fetchall()
        ]

    # Index latest outcome & funnel snapshots respecting as_of_cutoff if provided
    out_by_del: dict[str, dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
    for row in outcome_rows:
        if cutoff_date and date.fromisoformat(row["reported_on"]) > cutoff_date:
            continue
        key = (row["event"], row["stage"])
        prev = out_by_del[row["delivery_id"]].get(key)
        if prev is None or (row["reported_on"], row["report_id"]) > (
            prev["reported_on"],
            prev["report_id"],
        ):
            out_by_del[row["delivery_id"]][key] = row

    sec_by_del: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in secondary_rows:
        if cutoff_date and date.fromisoformat(row["reported_on"]) > cutoff_date:
            continue
        prev = sec_by_del[row["delivery_id"]].get(row["metric"])
        if prev is None or (row["reported_on"], row["report_id"]) > (
            prev["reported_on"],
            prev["report_id"],
        ):
            sec_by_del[row["delivery_id"]][row["metric"]] = row

    limits_by_pair: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in ad_limit_rows:
        if cutoff_date and date.fromisoformat(row["reported_on"]) > cutoff_date:
            continue
        limits_by_pair[(row["scope_id"], row["ad_id"])].append(row)

    stats = {
        "total_delivery_rows": len(deliveries),
        "peer_deliveries_excluded": 0,
        "after_cutoff_excluded": 0,
        "missing_outcome_stage_excluded": 0,
        "pending_or_unsettled_excluded": 0,
        "duplicate_signature_excluded": 0,
    }

    seen_signatures: set[tuple[Any, ...]] = set()
    records: list[dict[str, Any]] = []

    for d in deliveries:
        ad = ads[d["ad_id"]]
        if ad["ad_source"] != "campaign":
            stats["peer_deliveries_excluded"] += 1
            continue
        if cutoff_date and date.fromisoformat(d["delivery_date"]) > cutoff_date:
            stats["after_cutoff_excluded"] += 1
            continue

        did = d["delivery_id"]
        del_snaps = out_by_del.get(did, {})
        outcome_snaps = [v for (_, stage), v in del_snaps.items() if stage == "outcome"]
        if not outcome_snaps:
            stats["missing_outcome_stage_excluded"] += 1
            continue

        # Each delivery has at most 1 outcome event type in this dataset
        outcome = sorted(outcome_snaps, key=lambda x: (x["reported_on"], x["report_id"]))[-1]
        is_pending_outcome = outcome["count"] is None or (
            outcome["settles_on"] is not None
            and (cutoff_date is None or date.fromisoformat(outcome["settles_on"]) > cutoff_date)
        )
        if is_pending_outcome:
            stats["pending_or_unsettled_excluded"] += 1
            continue

        sig = (
            d["ad_id"],
            d["delivery_date"],
            d["impressions"],
            d["clicks"],
            d["spend_usd"],
            outcome["count"],
        )
        if deduplicate_clones and sig in seen_signatures:
            stats["duplicate_signature_excluded"] += 1
            continue
        seen_signatures.add(sig)

        scope = scopes[d["scope_id"]]
        funnel_snaps = [v for (_, stage), v in del_snaps.items() if stage == "funnel"]
        funnel = (
            sorted(funnel_snaps, key=lambda x: (x["reported_on"], x["report_id"]))[-1]
            if funnel_snaps
            else None
        )
        sec_snaps = list(sec_by_del.get(did, {}).values())
        sec = (
            sorted(sec_snaps, key=lambda x: (x["reported_on"], x["report_id"]))[-1]
            if sec_snaps
            else None
        )
        sec_settled = (
            sec is not None
            and sec["numerator"] is not None
            and sec["denominator"]
            and (
                sec["settles_on"] is None
                or (cutoff_date is not None and date.fromisoformat(sec["settles_on"]) <= cutoff_date)
            )
        )

        media_paths = _parse_media_paths(ad.get("media_path"))
        ad_copy = ad.get("ad_copy")
        cta = ad.get("cta")
        spend = float(d["spend_usd"])
        clicks = int(d["clicks"])
        impressions = int(d["impressions"])
        confirmed_outcomes = int(outcome["count"])

        # Collect limits known strictly before delivery_date for safe pre-delivery lookup
        pair_limits = [
            lim
            for lim in limits_by_pair.get((d["scope_id"], d["ad_id"]), [])
            if lim["reported_on"] < d["delivery_date"] and lim["effective_on"] < d["delivery_date"]
        ]
        latest_prior_limit = pair_limits[-1] if pair_limits else None

        records.append(
            {
                "delivery_id": did,
                "scope_id": d["scope_id"],
                "case_id": scope["case_id"],
                "campaign_id": ad["campaign_id"],
                "ad_id": d["ad_id"],
                "brand": ad["brand"],
                "delivery_date": d["delivery_date"],
                "spend_usd": spend,
                "impressions": impressions,
                "clicks": clicks,
                "interactions": d["interactions"],
                "video_starts": d["video_starts"],
                "ctr": (clicks / impressions) if impressions > 0 else None,
                "cpc_usd": (spend / clicks) if clicks > 0 else None,
                "confirmed_outcomes": confirmed_outcomes,
                "outcomes_per_usd": (confirmed_outcomes / spend) if spend > 0 else None,
                "click_to_outcome_rate": (confirmed_outcomes / clicks) if clicks > 0 else None,
                "outcome_event": outcome["event"],
                "outcome_reported_on": outcome["reported_on"],
                "funnel_count": funnel["count"] if funnel and funnel["count"] is not None else None,
                "funnel_reported_on": funnel["reported_on"] if funnel else None,
                "secondary_metric": sec["metric"] if sec else None,
                "secondary_rate": (sec["numerator"] / sec["denominator"]) if sec_settled else None,
                "secondary_reported_on": sec["reported_on"] if sec else None,
                "country": scope["country"],
                "region": scope["region"],
                "audience": scope["audience"],
                "platform": scope["platform"],
                "channel": scope["channel"],
                "device": scope["device"],
                "os": scope["os"],
                "language": scope["language"],
                "age_band": scope["age_band"],
                "eligible": scope["eligible"],
                "scope_max_spend_usd": scope["max_spend_usd"],
                "creative_format": _infer_creative_format(media_paths),
                "media_count": len(media_paths),
                "ad_copy_len": len(ad_copy) if ad_copy else 0,
                "has_ad_copy": 1 if ad_copy else 0,
                "has_cta": 1 if cta else 0,
                "cta_label": cta if cta else "__none__",
                "prior_ad_limit_max_spend": (
                    latest_prior_limit["max_spend_usd"] if latest_prior_limit else None
                ),
            }
        )

    stats["usable_records"] = len(records)
    return records, stats


def assign_near_duplicate_groups(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Assign connected-component split_group_id so exact/near-duplicates stay together.

    Links any two records sharing:
      - (ad_id, delivery_date, impressions, clicks, spend_usd)
      - (ad_id, impressions, clicks, spend_usd) across dates
      - (campaign_id, impressions, clicks, spend_usd, confirmed_outcomes)
    """
    n = len(records)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    key_buckets: dict[tuple[Any, ...], list[int]] = defaultdict(list)
    for idx, r in enumerate(records):
        key_buckets[
            ("5t", r["ad_id"], r["delivery_date"], r["impressions"], r["clicks"], r["spend_usd"])
        ].append(idx)
        key_buckets[
            ("nd_ad", r["ad_id"], r["impressions"], r["clicks"], r["spend_usd"])
        ].append(idx)
        key_buckets[
            (
                "nd_camp",
                r["campaign_id"],
                r["impressions"],
                r["clicks"],
                r["spend_usd"],
                r["confirmed_outcomes"],
            )
        ].append(idx)

    for idxs in key_buckets.values():
        if len(idxs) > 1:
            first = idxs[0]
            for other in idxs[1:]:
                union(first, other)

    group_sizes: dict[int, int] = defaultdict(int)
    for idx, r in enumerate(records):
        root = find(idx)
        r["split_group_id"] = f"grp_{root:04d}"
        group_sizes[root] += 1

    multi_groups = [sz for sz in group_sizes.values() if sz > 1]
    return {
        "total_records": n,
        "total_groups": len(group_sizes),
        "multi_record_groups_count": len(multi_groups),
        "records_in_multi_groups": sum(multi_groups),
        "max_group_size": max(group_sizes.values()) if group_sizes else 0,
    }


def compute_data_audit() -> dict[str, Any]:
    """Generate comprehensive Phase 1 data understanding statistics from read-only DBs."""
    records, build_stats = build_delivery_dataset(as_of_cutoff=None, deduplicate_clones=True)
    n = len(records)

    def _quantiles(vals: list[float]) -> dict[str, float]:
        s = sorted(vals)
        m = len(s)
        return {
            "count": m,
            "min": round(s[0], 4),
            "p25": round(s[m // 4], 4),
            "median": round(s[m // 2], 4),
            "p75": round(s[(3 * m) // 4], 4),
            "p95": round(s[int(0.95 * m)], 4),
            "max": round(s[-1], 4),
            "mean": round(sum(s) / m, 4),
        }

    missing_pct: dict[str, float] = {}
    check_cols = [
        "spend_usd",
        "impressions",
        "clicks",
        "interactions",
        "video_starts",
        "scope_max_spend_usd",
        "region",
        "language",
        "secondary_rate",
        "funnel_count",
        "prior_ad_limit_max_spend",
    ]
    for col in check_cols:
        miss = sum(1 for r in records if r[col] is None)
        missing_pct[col] = round((miss / n) * 100.0, 2)

    return {
        "build_stats": build_stats,
        "distinct_campaigns": len({r["campaign_id"] for r in records}),
        "distinct_ads": len({r["ad_id"] for r in records}),
        "distinct_cases": len({r["case_id"] for r in records}),
        "eligible_1_count": sum(1 for r in records if r["eligible"] == 1),
        "eligible_0_count": sum(1 for r in records if r["eligible"] == 0),
        "zero_confirmed_outcomes_count": sum(1 for r in records if r["confirmed_outcomes"] == 0),
        "date_range": {
            "min_delivery_date": min(r["delivery_date"] for r in records),
            "max_delivery_date": max(r["delivery_date"] for r in records),
        },
        "target_distributions": {
            "confirmed_outcomes": _quantiles([float(r["confirmed_outcomes"]) for r in records]),
            "outcomes_per_usd": _quantiles([float(r["outcomes_per_usd"]) for r in records]),
            "click_to_outcome_rate": _quantiles([float(r["click_to_outcome_rate"]) for r in records]),
            "spend_usd": _quantiles([float(r["spend_usd"]) for r in records]),
        },
        "missing_value_pct": missing_pct,
    }


if __name__ == "__main__":
    print(json.dumps(compute_data_audit(), indent=2))
