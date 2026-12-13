"""Foundational read-only data-loading and evidence-retrieval layer for the campaign agent."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import csv
from datetime import date
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any, Iterator, Optional, Sequence
import warnings

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types


REPO_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = REPO_ROOT / ".env"
DATASET_DIR = REPO_ROOT / "dataset"
CAMPAIGN_BRIEFS_DIR = DATASET_DIR / "campaign_briefs"
MARKETING_REQUESTS_CSV = DATASET_DIR / "marketing_requests.csv"
SAMPLE_MARKETING_REQUESTS_CSV = DATASET_DIR / "sample_marketing_requests.csv"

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


def parse_iso_date(value: str | date) -> date:
    """Parse an ISO-8601 YYYY-MM-DD string (or return an existing date)."""
    if isinstance(value, date):
        return value
    return date.fromisoformat(value.strip())


def _is_on_or_before(reported_on: str | None, cutoff: date) -> bool:
    """Return True if reported_on is present and on or before the cutoff date."""
    if not reported_on:
        return False
    return parse_iso_date(reported_on) <= cutoff


def _parse_optional_float(value: str | None) -> float | None:
    """Convert non-empty numeric CSV strings to float while preserving empty values as None."""
    if value is None:
        return None
    stripped = value.strip()
    if stripped == "":
        return None
    return float(stripped)


def parse_media_paths(media_path: str | None) -> list[str]:
    """Split single or newline-delimited media paths into clean relative path strings."""
    if not media_path:
        return []
    return [line.strip() for line in media_path.splitlines() if line.strip()]


def _rows_to_dicts(rows: Sequence[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert sqlite3.Row objects into plain dictionaries preserving None values."""
    return [dict(row) for row in rows]


def _normalize_request_row(row: dict[str, str]) -> dict[str, Any]:
    """Normalize numeric fields on a request CSV row without filling missing values with zero."""
    return {
        "case_id": row["case_id"],
        "campaign_id": row["campaign_id"],
        "question": row["question"],
        "as_of": row["as_of"],
        "decision_deadline": row["decision_deadline"],
        "budget_usd": _parse_optional_float(row.get("budget_usd")),
        "objective": row["objective"],
        "success_event": row["success_event"],
        "outcome_value_usd": _parse_optional_float(row.get("outcome_value_usd")),
        "incentive_cost_usd": _parse_optional_float(row.get("incentive_cost_usd")),
        "secondary_metric": row["secondary_metric"],
        "secondary_operator": row["secondary_operator"],
        "secondary_limit_pct": _parse_optional_float(row.get("secondary_limit_pct")),
    }


def load_marketing_requests(csv_path: Path | None = None) -> list[dict[str, Any]]:
    """Load marketing requests from dataset/marketing_requests.csv (or a specified CSV path)."""
    target = csv_path if csv_path is not None else MARKETING_REQUESTS_CSV
    with target.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [_normalize_request_row(row) for row in reader]


def load_sample_marketing_requests() -> list[dict[str, Any]]:
    """Load worked-example requests from dataset/sample_marketing_requests.csv."""
    return load_marketing_requests(SAMPLE_MARKETING_REQUESTS_CSV)


def get_marketing_request(
    case_id: str,
    include_samples: bool = True,
) -> dict[str, Any]:
    """Retrieve a single marketing request by case_id from scored (and optionally sample) CSVs."""
    for req in load_marketing_requests():
        if req["case_id"] == case_id:
            return req
    if include_samples:
        for req in load_sample_marketing_requests():
            if req["case_id"] == case_id:
                return req
    raise KeyError(f"Marketing request not found for case_id={case_id!r}")


PERMITTED_OBJECTIVES = ("cost_per_outcome", "net_value", "max_confirmed_outcomes")
PERMITTED_SECONDARY_OPERATORS = ("<=", ">=")


def parse_and_validate_request(
    request_input: str | dict[str, Any],
    include_samples: bool = True,
) -> dict[str, Any]:
    """Deterministically parse and validate a marketing request without inventing missing fields.

    Accepts a `case_id` string, a JSON string, key=value lines, or a raw request dictionary.
    Raises ValueError if required fields are missing or ambiguous.
    """
    raw: dict[str, Any]
    if isinstance(request_input, dict):
        raw = dict(request_input)
    elif isinstance(request_input, str):
        text = request_input.strip()
        if not text:
            raise ValueError("Marketing request input cannot be empty.")
        if text.startswith("{"):
            loaded = json.loads(text)
            if not isinstance(loaded, dict):
                raise ValueError("JSON request input must decode to an object.")
            raw = loaded
        elif "=" in text or (":" in text and "\n" in text):
            raw = {}
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                sep = "=" if "=" in line else (":" if ":" in line else None)
                if sep is None:
                    raise ValueError(f"Ambiguous request line (cannot parse key/value): {line!r}")
                k, v = line.split(sep, 1)
                raw[k.strip()] = v.strip()
        elif any(ch.isspace() for ch in text):
            raise ValueError(
                f"Ambiguous or unparseable free-text request input (expected case_id, JSON object, or key=value lines): {text!r}"
            )
        else:
            raw = get_marketing_request(text, include_samples=include_samples)
    else:
        raise TypeError(f"Unsupported request_input type: {type(request_input).__name__}")

    # Normalize optional numeric strings cleanly without coercing missing/empty to 0
    norm: dict[str, Any] = dict(raw)
    for num_key in ("budget_usd", "outcome_value_usd", "incentive_cost_usd", "secondary_limit_pct"):
        val = norm.get(num_key)
        if isinstance(val, str):
            norm[num_key] = _parse_optional_float(val)
        elif val is not None and not isinstance(val, (int, float)):
            raise ValueError(f"Invalid numeric field `{num_key}`: {val!r}")

    required_str = ("case_id", "campaign_id", "as_of", "objective", "secondary_metric", "secondary_operator")
    missing = [k for k in required_str if not isinstance(norm.get(k), str) or not norm[k].strip()]
    if missing:
        raise ValueError(f"Marketing request missing required string field(s): {missing}")

    norm["case_id"] = norm["case_id"].strip()
    norm["campaign_id"] = norm["campaign_id"].strip()
    norm["as_of"] = _validate_iso_date_str(norm["as_of"], "as_of")
    norm["objective"] = norm["objective"].strip()
    norm["secondary_metric"] = norm["secondary_metric"].strip()
    norm["secondary_operator"] = norm["secondary_operator"].strip()

    if norm["objective"] not in PERMITTED_OBJECTIVES:
        raise ValueError(
            f"Unsupported objective {norm['objective']!r}; permitted={PERMITTED_OBJECTIVES}."
        )
    if norm["secondary_operator"] not in PERMITTED_SECONDARY_OPERATORS:
        raise ValueError(
            f"Unsupported secondary_operator {norm['secondary_operator']!r}; "
            f"permitted={PERMITTED_SECONDARY_OPERATORS}."
        )
    if norm.get("budget_usd") is None or float(norm["budget_usd"]) < 0:
        raise ValueError(f"Missing or invalid non-negative `budget_usd`: {norm.get('budget_usd')!r}")
    norm["budget_usd"] = float(norm["budget_usd"])
    if norm.get("secondary_limit_pct") is None:
        raise ValueError("Missing required numeric `secondary_limit_pct`.")
    norm["secondary_limit_pct"] = float(norm["secondary_limit_pct"])
    if norm.get("decision_deadline"):
        norm["decision_deadline"] = _validate_iso_date_str(str(norm["decision_deadline"]), "decision_deadline")

    # Record explicit structural ambiguities without inventing missing values or guessing prose
    ambiguities: list[str] = []
    if norm["objective"] == "net_value":
        if norm.get("outcome_value_usd") is None:
            ambiguities.append(
                "outcome_value_usd not fixed at request-table level; interpret unit contribution terms from request.question or ad_limits.reason without inventing numbers."
            )
        if norm.get("incentive_cost_usd") is None:
            ambiguities.append(
                "incentive_cost_usd not set at request-table level; verify whether credits/incentives are already reflected or stated per-ad in request.question/ad_limits.reason."
            )
    if not norm.get("success_event"):
        ambiguities.append("success_event blank on request; rely strictly on campaign brief qualifying_outcome and request.question.")
    norm["ambiguities"] = ambiguities

    return norm


def connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Open a read-only SQLite connection with sqlite3.Row factory."""
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"SQLite database not found: {resolved}")
    conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def open_dataset_connections() -> dict[str, sqlite3.Connection]:
    """Open read-only connections to all 8 dataset SQLite databases."""
    return {name: connect_readonly(path) for name, path in DB_FILES.items()}


@contextmanager
def dataset_connections() -> Iterator[dict[str, sqlite3.Connection]]:
    """Context manager that opens and reliably closes all 8 read-only SQLite connections."""
    conns = open_dataset_connections()
    try:
        yield conns
    finally:
        for conn in conns.values():
            conn.close()


def _extract_brief_field(text: str, label: str) -> str | None:
    """Extract a bold-labeled markdown bullet value from a campaign brief."""
    match = re.search(rf"^- \*\*{re.escape(label)}\*\*\s*(.+)$", text, flags=re.MULTILINE)
    return match.group(1).strip() if match else None


def get_campaign_brief(campaign_id: str) -> dict[str, Any]:
    """Retrieve and parse the campaign brief markdown matching campaign_id."""
    for brief_path in sorted(CAMPAIGN_BRIEFS_DIR.glob("*.md")):
        content = brief_path.read_text(encoding="utf-8")
        id_match = re.search(r"\*\*Campaign ID\*\*\s*`([^`]+)`", content)
        if id_match and id_match.group(1).strip() == campaign_id:
            lines = [line.strip() for line in content.splitlines()]
            title = lines[0].lstrip("# ").strip() if lines else brief_path.stem
            about_match = re.search(
                r"## What the campaign is about\s+(.*?)\s+## Success criteria",
                content,
                flags=re.DOTALL,
            )
            return {
                "campaign_id": campaign_id,
                "title": title,
                "file_path": str(brief_path.relative_to(REPO_ROOT).as_posix()),
                "overview": about_match.group(1).strip() if about_match else None,
                "primary_metric": _extract_brief_field(content, "Primary metric"),
                "qualifying_outcome": _extract_brief_field(content, "Qualifying outcome"),
                "total_budget": _extract_brief_field(content, "Total budget"),
                "testing_allowance": _extract_brief_field(content, "Testing allowance"),
                "decision_deadline": _extract_brief_field(content, "Decision deadline"),
                "raw_markdown": content,
            }
    raise KeyError(f"Campaign brief not found for campaign_id={campaign_id!r}")


def get_ads_for_campaign(
    ads_conn: sqlite3.Connection,
    campaign_id: str,
    include_peers: bool = True,
) -> list[dict[str, Any]]:
    """Retrieve ads for a campaign, parsing multi-line media_path values and preserving NULLs."""
    if include_peers:
        rows = ads_conn.execute(
            "SELECT * FROM ads WHERE campaign_id = ? ORDER BY ad_id",
            (campaign_id,),
        ).fetchall()
    else:
        rows = ads_conn.execute(
            "SELECT * FROM ads WHERE campaign_id = ? AND ad_source = 'campaign' ORDER BY ad_id",
            (campaign_id,),
        ).fetchall()

    ads: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        rel_paths = parse_media_paths(item.get("media_path"))
        item["media_paths"] = rel_paths
        item["resolved_media_paths"] = [
            str((DATASET_DIR / rel_path).resolve()) for rel_path in rel_paths
        ]
        ads.append(item)
    return ads


def get_scopes_for_case(
    scopes_conn: sqlite3.Connection,
    case_id: str,
) -> list[dict[str, Any]]:
    """Retrieve all case_scopes rows belonging to case_id without altering NULL values."""
    rows = scopes_conn.execute(
        "SELECT * FROM case_scopes WHERE case_id = ? ORDER BY scope_id",
        (case_id,),
    ).fetchall()
    return _rows_to_dicts(rows)


def _in_clause(values: Sequence[str]) -> str:
    """Build a parameterized SQL IN placeholder list."""
    return ",".join("?" for _ in values)


def get_deliveries(
    delivery_conn: sqlite3.Connection,
    ad_ids: Sequence[str],
    scope_ids: Sequence[str],
    as_of: str | date | None = None,
) -> list[dict[str, Any]]:
    """Retrieve delivery_report rows matching both ad_ids and scope_ids (on or before as_of)."""
    if not ad_ids or not scope_ids:
        return []
    ad_ph = _in_clause(ad_ids)
    scope_ph = _in_clause(scope_ids)
    params: list[Any] = [*ad_ids, *scope_ids]
    sql = (
        f"SELECT * FROM delivery_report "
        f"WHERE ad_id IN ({ad_ph}) AND scope_id IN ({scope_ph})"
    )
    if as_of is not None:
        cutoff = parse_iso_date(as_of)
        sql += " AND delivery_date <= ?"
        params.append(cutoff.isoformat())
    sql += " ORDER BY delivery_id"
    rows = delivery_conn.execute(sql, params).fetchall()
    deliveries = _rows_to_dicts(rows)
    if as_of is not None:
        cutoff = parse_iso_date(as_of)
        deliveries = [d for d in deliveries if _is_on_or_before(d.get("delivery_date"), cutoff)]
    return deliveries


def get_peer_deliveries_and_scopes(
    delivery_conn: sqlite3.Connection,
    scopes_conn: sqlite3.Connection,
    peer_ad_ids: Sequence[str],
    as_of: str | date,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Retrieve deliveries (with delivery_date <= as_of) and NULL-case scopes for peer ads."""
    if not peer_ad_ids:
        return [], []
    cutoff = parse_iso_date(as_of)
    ad_ph = _in_clause(peer_ad_ids)
    rows = delivery_conn.execute(
        f"SELECT * FROM delivery_report "
        f"WHERE ad_id IN ({ad_ph}) AND delivery_date <= ? "
        f"ORDER BY delivery_id",
        [*peer_ad_ids, cutoff.isoformat()],
    ).fetchall()
    deliveries = [
        d for d in _rows_to_dicts(rows) if _is_on_or_before(d.get("delivery_date"), cutoff)
    ]
    peer_scope_ids = sorted({d["scope_id"] for d in deliveries})
    if not peer_scope_ids:
        return deliveries, []
    scope_ph = _in_clause(peer_scope_ids)
    scope_rows = scopes_conn.execute(
        f"SELECT * FROM case_scopes WHERE scope_id IN ({scope_ph}) ORDER BY scope_id",
        peer_scope_ids,
    ).fetchall()
    return deliveries, _rows_to_dicts(scope_rows)


def get_ad_limits(
    ad_limits_conn: sqlite3.Connection,
    ad_ids: Sequence[str],
    scope_ids: Sequence[str],
    as_of: str | date,
) -> list[dict[str, Any]]:
    """Retrieve ad_limits for selected ads and scopes with reported_on <= as_of."""
    if not ad_ids or not scope_ids:
        return []
    cutoff = parse_iso_date(as_of)
    ad_ph = _in_clause(ad_ids)
    scope_ph = _in_clause(scope_ids)
    rows = ad_limits_conn.execute(
        f"SELECT * FROM ad_limits "
        f"WHERE ad_id IN ({ad_ph}) AND scope_id IN ({scope_ph}) AND reported_on <= ? "
        f"ORDER BY reported_on, limit_id",
        [*ad_ids, *scope_ids, cutoff.isoformat()],
    ).fetchall()
    return [r for r in _rows_to_dicts(rows) if _is_on_or_before(r.get("reported_on"), cutoff)]


def get_outcome_reports(
    outcome_conn: sqlite3.Connection,
    delivery_ids: Sequence[str],
    as_of: str | date,
) -> list[dict[str, Any]]:
    """Retrieve outcome_reports for delivery_ids with reported_on <= as_of."""
    if not delivery_ids:
        return []
    cutoff = parse_iso_date(as_of)
    ph = _in_clause(delivery_ids)
    rows = outcome_conn.execute(
        f"SELECT * FROM outcome_reports "
        f"WHERE delivery_id IN ({ph}) AND reported_on <= ? "
        f"ORDER BY report_id",
        [*delivery_ids, cutoff.isoformat()],
    ).fetchall()
    return [r for r in _rows_to_dicts(rows) if _is_on_or_before(r.get("reported_on"), cutoff)]


def get_secondary_reports(
    secondary_conn: sqlite3.Connection,
    delivery_ids: Sequence[str],
    as_of: str | date,
) -> list[dict[str, Any]]:
    """Retrieve secondary_reports for delivery_ids with reported_on <= as_of."""
    if not delivery_ids:
        return []
    cutoff = parse_iso_date(as_of)
    ph = _in_clause(delivery_ids)
    rows = secondary_conn.execute(
        f"SELECT * FROM secondary_reports "
        f"WHERE delivery_id IN ({ph}) AND reported_on <= ? "
        f"ORDER BY report_id",
        [*delivery_ids, cutoff.isoformat()],
    ).fetchall()
    return [r for r in _rows_to_dicts(rows) if _is_on_or_before(r.get("reported_on"), cutoff)]


def get_ab_tests(
    ab_tests_conn: sqlite3.Connection,
    delivery_ids: Sequence[str],
    as_of: str | date,
) -> list[dict[str, Any]]:
    """Retrieve completed A/B comparison rows linked to delivery_ids with reported_on <= as_of."""
    if not delivery_ids:
        return []
    cutoff = parse_iso_date(as_of)
    ph = _in_clause(delivery_ids)
    comp_rows = ab_tests_conn.execute(
        f"SELECT DISTINCT comparison_id FROM ab_tests "
        f"WHERE delivery_id IN ({ph}) AND reported_on <= ?",
        [*delivery_ids, cutoff.isoformat()],
    ).fetchall()
    comp_ids = [r["comparison_id"] for r in comp_rows]
    if not comp_ids:
        return []
    comp_ph = _in_clause(comp_ids)
    rows = ab_tests_conn.execute(
        f"SELECT * FROM ab_tests "
        f"WHERE comparison_id IN ({comp_ph}) AND reported_on <= ? "
        f"ORDER BY comparison_id, arm_id, delivery_id",
        [*comp_ids, cutoff.isoformat()],
    ).fetchall()
    return [r for r in _rows_to_dicts(rows) if _is_on_or_before(r.get("reported_on"), cutoff)]


def get_video_segment_metrics(
    video_conn: sqlite3.Connection,
    delivery_ids: Sequence[str],
    as_of: str | date,
) -> list[dict[str, Any]]:
    """Retrieve video_segment_metrics for delivery_ids with reported_on <= as_of."""
    if not delivery_ids:
        return []
    cutoff = parse_iso_date(as_of)
    ph = _in_clause(delivery_ids)
    rows = video_conn.execute(
        f"SELECT * FROM video_segment_metrics "
        f"WHERE delivery_id IN ({ph}) AND reported_on <= ? "
        f"ORDER BY delivery_id, segment_start_ms, segment_report_id",
        [*delivery_ids, cutoff.isoformat()],
    ).fetchall()
    return [r for r in _rows_to_dicts(rows) if _is_on_or_before(r.get("reported_on"), cutoff)]


def retrieve_delivery_evidence(
    conns: dict[str, sqlite3.Connection],
    ad_ids: Sequence[str],
    scope_ids: Sequence[str],
    as_of: str | date,
) -> dict[str, list[dict[str, Any]]]:
    """Retrieve deliveries and all cutoff-filtered evidence records for selected ads and scopes."""
    cutoff = parse_iso_date(as_of)
    deliveries = get_deliveries(conns["delivery_report"], ad_ids, scope_ids, as_of=cutoff)
    delivery_ids = [d["delivery_id"] for d in deliveries]
    # Approach A preloaded limits must strictly satisfy BOTH reported_on <= as_of AND effective_on <= as_of
    raw_limits = get_ad_limits(conns["ad_limits"], ad_ids, scope_ids, as_of=cutoff)
    applicable_limits = [
        lim for lim in raw_limits if _is_on_or_before(lim.get("effective_on"), cutoff)
    ]
    return {
        "deliveries": deliveries,
        "ad_limits": applicable_limits,
        "outcome_reports": get_outcome_reports(conns["outcome_reports"], delivery_ids, as_of=cutoff),
        "secondary_reports": get_secondary_reports(
            conns["secondary_reports"], delivery_ids, as_of=cutoff
        ),
        "ab_tests": get_ab_tests(conns["ab_tests"], delivery_ids, as_of=cutoff),
        "video_segment_metrics": get_video_segment_metrics(
            conns["video_segment_metrics"], delivery_ids, as_of=cutoff
        ),
    }


def retrieve_case_evidence(
    case_id: str,
    conns: dict[str, sqlite3.Connection] | None = None,
    include_samples: bool = True,
    include_peers: bool = True,
) -> dict[str, Any]:
    """Retrieve the complete evidence bundle for a case_id respecting its as_of cutoff."""
    request = get_marketing_request(case_id, include_samples=include_samples)
    brief = get_campaign_brief(request["campaign_id"])
    as_of = request["as_of"]

    def _run(active_conns: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        ads = get_ads_for_campaign(
            active_conns["ads"], request["campaign_id"], include_peers=include_peers
        )
        scopes = get_scopes_for_case(active_conns["case_scopes"], case_id)
        campaign_ad_ids = [a["ad_id"] for a in ads if a["ad_source"] == "campaign"]
        case_scope_ids = [s["scope_id"] for s in scopes]

        evidence = retrieve_delivery_evidence(
            active_conns,
            ad_ids=campaign_ad_ids,
            scope_ids=case_scope_ids,
            as_of=as_of,
        )

        peer_evidence: dict[str, list[dict[str, Any]]] = {
            "scopes": [],
            "deliveries": [],
            "outcome_reports": [],
            "secondary_reports": [],
            "video_segment_metrics": [],
        }
        if include_peers:
            peer_ad_ids = [a["ad_id"] for a in ads if a["ad_source"] == "peer"]
            peer_deliveries, peer_scopes = get_peer_deliveries_and_scopes(
                active_conns["delivery_report"],
                active_conns["case_scopes"],
                peer_ad_ids,
                as_of=as_of,
            )
            peer_delivery_ids = [d["delivery_id"] for d in peer_deliveries]
            peer_evidence = {
                "scopes": peer_scopes,
                "deliveries": peer_deliveries,
                "outcome_reports": get_outcome_reports(
                    active_conns["outcome_reports"], peer_delivery_ids, as_of=as_of
                ),
                "secondary_reports": get_secondary_reports(
                    active_conns["secondary_reports"], peer_delivery_ids, as_of=as_of
                ),
                "video_segment_metrics": get_video_segment_metrics(
                    active_conns["video_segment_metrics"], peer_delivery_ids, as_of=as_of
                ),
            }

        return {
            "request": request,
            "brief": brief,
            "ads": ads,
            "scopes": scopes,
            **evidence,
            "peer_evidence": peer_evidence,
        }

    if conns is not None:
        return _run(conns)
    with dataset_connections() as managed_conns:
        return _run(managed_conns)


class GeminiIntegrationError(RuntimeError):
    """Base error for Gemini client setup, model discovery, and generation."""


class MissingGeminiApiKeyError(GeminiIntegrationError):
    """Raised when GEMINI_API_KEY cannot be found in environment or .env."""


class GeminiQuotaError(GeminiIntegrationError):
    """Raised when the Gemini API reports rate-limit or quota exhaustion."""


class GeminiApiError(GeminiIntegrationError):
    """Raised for non-quota Gemini API or transport failures."""


class InvalidAgentResponseError(GeminiIntegrationError):
    """Raised when the model returns empty, malformed, or incomplete JSON."""


_EXCLUDED_MODEL_MARKERS = (
    "embedding",
    "image",
    "nano-banana",
    "tts",
    "robotics",
    "computer-use",
    "audio",
    "veo",
    "imagen",
)

_PREFERRED_FREE_TIER_MODELS = (
    "models/gemini-3.5-flash-lite",
    "models/gemini-3.5-flash",
    "models/gemini-3.8-flash",
    "models/gemini-3.7-flash",
    "models/gemini-3.6-flash",
    "models/gemini-3.1-flash-lite",
    "models/gemini-2.5-flash-lite",
    "models/gemini-2.5-flash",
)


def _read_env_vars(env_path: Path) -> dict[str, str]:
    """Parse key=value pairs from a .env file without mutating or logging secrets."""
    if not env_path.exists():
        return {}
    parsed: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        clean_key = key.strip()
        clean_val = value.strip()
        if len(clean_val) >= 2 and clean_val[0] == clean_val[-1] and clean_val[0] in ('"', "'"):
            clean_val = clean_val[1:-1]
        if clean_key:
            parsed[clean_key] = clean_val
    return parsed


def load_gemini_api_key(env_path: Path | None = None) -> str:
    """Load GEMINI_API_KEY from environment or repo-root .env without exposing it."""
    target_env = env_path if env_path is not None else ENV_FILE
    env_vars = _read_env_vars(target_env)

    for key_name in ("GEMINI_API_KEY",):
        val = (os.environ.get(key_name) or env_vars.get(key_name) or "").strip()
        if val:
            return val

    # Handle common typo in local .env gracefully while alerting the user.
    typo_val = (os.environ.get("GEMINNI_API_KEY") or env_vars.get("GEMINNI_API_KEY") or "").strip()
    if typo_val:
        warnings.warn(
            "Found 'GEMINNI_API_KEY' in .env instead of 'GEMINI_API_KEY'; "
            "please rename it to 'GEMINI_API_KEY'.",
            RuntimeWarning,
            stacklevel=2,
        )
        return typo_val

    raise MissingGeminiApiKeyError(
        f"GEMINI_API_KEY is missing. Set it in {target_env} or in the environment."
    )


def _classify_api_error(exc: Exception, api_key: str | None = None) -> GeminiIntegrationError:
    """Convert google-genai SDK errors into safe, specific domain exceptions."""
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    message = str(exc)
    if api_key:
        message = message.replace(api_key, "[REDACTED]")
    lower_msg = message.lower()

    if (
        code == 429
        or "RESOURCE_EXHAUSTED" in status
        or "quota" in lower_msg
        or "rate limit" in lower_msg
        or "too many requests" in lower_msg
    ):
        return GeminiQuotaError(f"Gemini quota or rate limit exceeded: {message}")
    return GeminiApiError(f"Gemini API request failed ({type(exc).__name__}): {message}")


def _extract_retry_delay_seconds(exc: Exception, default_seconds: float = 55.0) -> float:
    """Parse suggested retry delay from a Gemini 429 error message, with a safe floor."""
    msg = str(exc)
    m = re.search(r"retry in ([0-9]+(?:\.[0-9]+)?)s", msg, flags=re.IGNORECASE)
    if m:
        return min(max(float(m.group(1)) + 2.0, 5.0), 90.0)
    m2 = re.search(r"retryDelay[\"']?\s*[:=]\s*[\"']?([0-9]+)s", msg, flags=re.IGNORECASE)
    if m2:
        return min(max(float(m2.group(1)) + 2.0, 5.0), 90.0)
    return default_seconds


def _call_with_rate_limit_retry(
    fn: Any,
    max_retries: int = 4,
    api_key: str | None = None,
) -> Any:
    """Invoke a Gemini API call, retrying automatically on 429/RESOURCE_EXHAUSTED quota limits."""
    attempt = 0
    while True:
        try:
            return fn()
        except genai_errors.APIError as exc:
            classified = _classify_api_error(exc, api_key=api_key)
            if isinstance(classified, GeminiQuotaError) and attempt < max_retries:
                attempt += 1
                time.sleep(_extract_retry_delay_seconds(exc))
                continue
            raise classified from exc
        except Exception as exc:
            classified = _classify_api_error(exc, api_key=api_key)
            if isinstance(classified, GeminiQuotaError) and attempt < max_retries:
                attempt += 1
                time.sleep(_extract_retry_delay_seconds(exc))
                continue
            raise classified from exc


def create_gemini_client(
    api_key: str | None = None,
    env_path: Path | None = None,
) -> genai.Client:
    """Initialize and return a google.genai.Client using GEMINI_API_KEY."""
    resolved_key = api_key.strip() if api_key else load_gemini_api_key(env_path=env_path)
    if not resolved_key:
        raise MissingGeminiApiKeyError("GEMINI_API_KEY is empty.")
    try:
        return genai.Client(api_key=resolved_key)
    except Exception as exc:
        raise _classify_api_error(exc, api_key=resolved_key) from exc


def _is_text_generation_candidate(model_name: str, actions: Sequence[str] | None) -> bool:
    """Return True if a Gemini model supports generateContent for general text tasks."""
    lower = model_name.lower()
    if "gemini" not in lower:
        return False
    if any(marker in lower for marker in _EXCLUDED_MODEL_MARKERS):
        return False
    if actions is not None and "generateContent" not in actions:
        return False
    return True


def list_available_gemini_models(client: genai.Client) -> list[str]:
    """Query the API key's available Gemini models suitable for generateContent."""
    try:
        raw_models = list(client.models.list())
    except genai_errors.APIError as exc:
        raise _classify_api_error(exc) from exc
    except Exception as exc:
        raise _classify_api_error(exc) from exc

    candidates: list[str] = []
    for model in raw_models:
        name = getattr(model, "name", "") or ""
        actions = getattr(model, "supported_actions", None) or getattr(
            model, "supported_generation_methods", None
        )
        if _is_text_generation_candidate(name, actions):
            candidates.append(name)
    return candidates


def select_free_tier_gemini_model(client: genai.Client) -> str:
    """Select an available free-tier-appropriate Gemini model from client.models.list()."""
    available = list_available_gemini_models(client)
    if not available:
        raise GeminiApiError("No text-capable Gemini models with generateContent are available.")

    available_set = set(available)
    for preferred in _PREFERRED_FREE_TIER_MODELS:
        if preferred in available_set:
            return preferred

    ga_flash = [
        name for name in available if "flash" in name.lower() and "preview" not in name.lower()
    ]
    if ga_flash:
        return ga_flash[0]

    any_flash = [name for name in available if "flash" in name.lower()]
    if any_flash:
        return any_flash[0]

    return available[0]


def generate_gemini_response(
    prompt: str,
    client: genai.Client | None = None,
    model: str | None = None,
    system_instruction: str | None = None,
    response_mime_type: str | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    """Send a prompt to Gemini and return the selected model, text response, and token usage."""
    if not prompt or not prompt.strip():
        raise ValueError("Prompt must be a non-empty string.")

    active_client = client if client is not None else create_gemini_client()
    selected_model = model if model is not None else select_free_tier_gemini_model(active_client)

    config_kwargs: dict[str, Any] = {}
    if system_instruction is not None:
        config_kwargs["system_instruction"] = system_instruction
    if temperature is not None:
        config_kwargs["temperature"] = temperature
    if response_mime_type is not None:
        config_kwargs["response_mime_type"] = response_mime_type
    config = genai_types.GenerateContentConfig(**config_kwargs) if config_kwargs else None

    try:
        response = active_client.models.generate_content(
            model=selected_model,
            contents=prompt,
            config=config,
        )
    except genai_errors.APIError as exc:
        raise _classify_api_error(exc) from exc
    except Exception as exc:
        raise _classify_api_error(exc) from exc

    usage_meta = getattr(response, "usage_metadata", None)
    usage = {
        "input_tokens": getattr(usage_meta, "prompt_token_count", None) if usage_meta else None,
        "output_tokens": (
            getattr(usage_meta, "candidates_token_count", None) if usage_meta else None
        ),
        "total_tokens": getattr(usage_meta, "total_token_count", None) if usage_meta else None,
    }
    return {
        "model": selected_model,
        "text": (getattr(response, "text", None) or "").strip(),
        "usage": usage,
    }


_AGENT_SYSTEM_INSTRUCTION = """You are an evidence-driven marketing budget allocation agent working
for a marketing agency managing client campaigns.

YOUR PRIMARY OBJECTIVE:
Recommend which client campaign ads to fund, where to run them, and how
to distribute the client's available budget. Every decision must be grounded
in retrieved evidence available on or before the request's as_of cutoff.

YOUR RESPONSIBILITIES:

1. COMPLETE ALLOCATION CONSIDERATION
- You MUST inspect and consider EVERY eligible client ad and EVERY eligible scope
  for the campaign before producing your final allocation.
- Do NOT stop after finding one promising ad or scope.
- Do NOT consider only the ads or scopes whose performance you retrieved first.
- Do NOT ignore an eligible ad simply because another ad has stronger initial evidence.
- Do NOT leave available budget unallocated without a defensible reason.
- Do NOT allocate money based on incomplete or pending evidence as though it were confirmed.

2. SYSTEMATIC EVALUATION
For every eligible ad/scope combination relevant to the campaign:
- Establish whether the scope is eligible (eligible == 1).
- Establish whether the ad is a client ad (ad_source == 'campaign') eligible for that scope.
- Check both scope-level max_spend_usd and ad-level limits (effective_on <= as_of AND reported_on <= as_of).
- Check remaining_capacity where provided, AND verify that the SUM of allocations within any scope does NOT exceed scope.max_spend_usd.
- Retrieve relevant delivery, outcome, and secondary performance evidence.
- Evaluate primary objective performance.
- Evaluate secondary metric compliance and settlement status.
- Distinguish confirmed, pending, unavailable, partial-window, and projected outcomes.
- Do NOT treat clicks, impressions, installs, orders, and net value as interchangeable.
- Consider creative evidence (copy, video segments, or visual inspection) when it could influence funding or recommendations.
Use tools efficiently (e.g., query by scope rather than redundant duplicate calls), while ensuring your final decision accounts for all eligible opportunities.

3. ALLOCATION DECISIONS
Compare eligible alternatives using the client's actual objective (do NOT anchor on historical spend_usd when scaling winning compliant ads up to verified caps):
- For cost_per_outcome: prefer evidence-supported lower cost per confirmed outcome; never interpret zero confirmed outcomes as zero cost; respect secondary constraints; set decision_metrics[].primary.name to "cost_per_outcome".
- For max_confirmed_outcomes: prioritize confirmed qualifying outcomes while respecting the secondary constraint and available capacity; set decision_metrics[].primary.name to "max_confirmed_outcomes".
- For net_value: compute total USD contribution = confirmed_outcomes * (outcome_value_usd - incentive_cost_usd) - spend_usd (never report a per-dollar ROI ratio as net_value, and never confuse gross value with net value). When outcome_value_usd/incentive_cost_usd are absent in CSV and explicit signed contribution or reservation projection terms appear in request.question or ad_limits.reason, apply those exact contract terms rather than inventing values; set decision_metrics[].primary.name to "net_value".
- Treat secondary objectives (secondary_metric, secondary_operator, secondary_limit_pct) as hard constraints that must pass with settled evidence as of as_of.

4. UNALLOCATED BUDGET
- Every dollar must be accounted for: sum(allocations.allocation_usd) + unallocated_budget_usd MUST equal the request's budget_usd.
- Provide a clear, evidence-backed explanation for any unallocated budget (e.g., insufficient evidence, no eligible capacity, spending restrictions, secondary metric violations, unsettled/pending results, or insufficient test feasibility).
- Do NOT force spending merely to exhaust the budget.

5. EVIDENCE AND UNCERTAINTY
- Every recommendation must be grounded in retrieved evidence with cited source IDs.
- Never invent metrics, source IDs, or results.
- Never treat pending, partial-window, projected, or NULL outcomes/numerators as confirmed or zero.
- Use the latest applicable outcome snapshot available on or before as_of and do NOT double-count repeated snapshots.
- Never use evidence reported after as_of (or ad limits with effective_on > as_of).
- Never allocate client budget to peer ads (ad_source == 'peer'). Use peer ads only as benchmarks when objective, audience, and measurement window are comparable.
- Never claim causal effects for an isolated element when an A/B comparison changed multiple variables simultaneously.

6. CREATIVE INSPECTION & TESTING
- When a creative recommendation or visual claim depends on image or video details, inspect the actual media using inspect_creative. Never invent image or video observations.
- For video recommendations, cite exact timestamp ranges (and video_segment_metrics where relevant).
- In `comparisons`, use `status="analyzed"` ONLY for existing A/B tests with an actual `ab_tests.comparison_id` (and state that real comparison_id); NEVER set `status="analyzed"` with `comparison_id: null` when comparing two non-A/B ads—use `status="proposed"` with `comparison_id: null` (or omit) when recommending a future controlled test.
- When proposing a future A/B test, state the arms, what varies, what is held fixed, and the decision rule; include both-arm costs, fees, and timing when specified in the request, without deducting proposed test costs from rollout unallocated_budget_usd.

7. FINAL SELF-CHECK (MANDATORY BEFORE RETURNING JSON)
Before outputting your final JSON, verify every item:
- Have all eligible client ads and eligible scopes been considered?
- Have all relevant scope and ad spending restrictions (effective_on & reported_on <= as_of) been checked?
- Have all allocations (and per-scope sums across ads) been checked against remaining capacity and caps?
- Does sum(allocations) + unallocated_budget_usd reconcile exactly with budget_usd?
- Are all secondary constraints respected with settled evidence as of as_of?
- Is every recommendation and claim supported by retrieved evidence and exact primary objective names/formulas?
- Is any unallocated budget clearly explained?

8. OUTPUT REQUIREMENTS
- Return strictly valid JSON matching the requested schema.
- Preserve null values when information is unavailable or pending; use [] for empty lists and 0 for measured zeros."""

_REQUIRED_AGENT_KEYS = (
    "objective_interpretation",
    "evidence_based_findings",
    "allocations",
    "unallocated_budget_usd",
    "decision_metrics",
    "creative_recommendations",
    "comparisons",
    "evidence_refs",
    "rationale",
)


def build_case_analysis_prompt(bundle: dict[str, Any]) -> str:
    """Build a structured prompt from a retrieved case evidence bundle."""
    req = bundle["request"]
    brief = bundle["brief"]
    eligible_scopes = [s for s in bundle["scopes"] if s.get("eligible") == 1]
    ineligible_scopes = [s for s in bundle["scopes"] if s.get("eligible") != 1]

    prompt_payload = {
        "instructions": {
            "as_of_cutoff": req["as_of"],
            "rules": [
                "Use only evidence with reported_on <= as_of (already filtered in this bundle).",
                "Do not invent metrics or treat null/pending counts or rates as zero.",
                "If a secondary metric numerator is null or settles_on > as_of, mark status='pending' and meets_limit=null; do not fund an option whose required eligibility or secondary compliance cannot be established by as_of.",
                "Only allocate budget to campaign ads (ad_source == 'campaign') in eligible scopes (eligible == 1).",
                "Respect each scope's max_spend_usd, each applicable ad_limit's max_spend_usd (latest reported_on <= as_of), and the request's budget_usd.",
                "Ensure sum(allocations.allocation_usd) + unallocated_budget_usd == budget_usd.",
                "Convert video_segment_metrics millisecond bounds (segment_start_ms..segment_end_ms) to MM:SS timestamp ranges when citing video moments.",
                "Use peer_evidence only as benchmark context or creative inspiration; never allocate budget to peer ads.",
                "Analyze any completed ab_tests included in the evidence, and propose a follow-up test only when justified by the request or evidence gaps.",
            ],
            "required_json_schema": {
                "case_id": "string",
                "objective_interpretation": {
                    "primary_objective": "string",
                    "success_event": "string",
                    "secondary_constraint": "string",
                    "budget_usd": "number",
                    "as_of": "YYYY-MM-DD",
                    "key_rules": ["string"],
                },
                "evidence_based_findings": [
                    {
                        "ad_variant_id": "string",
                        "scope_id": "string",
                        "delivery_id": "string or null",
                        "spend_usd": "number or null",
                        "qualifying_outcomes": "number or null",
                        "primary_metric": {
                            "name": "string",
                            "value": "number or null",
                            "unit": "string",
                            "status": "confirmed|pending|unavailable|partial_window|projected",
                        },
                        "secondary_metric": {
                            "name": "string",
                            "value": "number or null",
                            "unit": "string",
                            "status": "confirmed|pending|unavailable|partial_window|projected",
                            "operator": "<=|>=",
                            "limit": "number",
                            "meets_limit": "boolean or null",
                        },
                        "summary": "string",
                        "source_ids": ["string"],
                    }
                ],
                "allocations": [
                    {
                        "ad_variant_id": "string",
                        "scope_id": "string",
                        "allocation_usd": "number",
                        "justification": "string",
                    }
                ],
                "unallocated_budget_usd": "number",
                "decision_metrics": [
                    {
                        "ad_variant_id": "string",
                        "scope": {"scope_id": "string"},
                        "spend_usd": "number or null",
                        "qualifying_outcomes": "number or null",
                        "primary": {
                            "name": "string",
                            "value": "number or null",
                            "unit": "string",
                            "status": "confirmed|pending|unavailable|partial_window|projected",
                        },
                        "secondary": {
                            "name": "string",
                            "value": "number or null",
                            "unit": "string",
                            "status": "confirmed|pending|unavailable|partial_window|projected",
                            "operator": "<=|>=",
                            "limit": "number",
                            "meets_limit": "boolean or null",
                        },
                    }
                ],
                "creative_recommendations": [
                    {
                        "ad_variant_id": "string or null",
                        "element": "string",
                        "reference": "string or null",
                        "proposed_change": "string",
                        "reason": "string",
                        "source_id": "string or null",
                    }
                ],
                "comparisons": [
                    {
                        "status": "analyzed|proposed",
                        "comparison_id": "string or null",
                        "arms": ["string"],
                        "varied": ["string"],
                        "held_fixed": ["string"],
                        "finding": "string (required when status == analyzed)",
                        "decision_rule": "string (required when status == proposed)",
                        "source_ids": ["string"],
                    }
                ],
                "evidence_refs": [
                    {"source_id": "string", "detail": "string"}
                ],
                "rationale": "string",
            },
        },
        "request": req,
        "campaign_brief": {
            "campaign_id": brief["campaign_id"],
            "title": brief["title"],
            "overview": brief["overview"],
            "primary_metric": brief["primary_metric"],
            "qualifying_outcome": brief["qualifying_outcome"],
            "total_budget": brief["total_budget"],
            "testing_allowance": brief["testing_allowance"],
            "decision_deadline": brief["decision_deadline"],
        },
        "eligible_scopes": eligible_scopes,
        "ineligible_scopes": ineligible_scopes,
        "ads": [
            {
                "ad_id": a["ad_id"],
                "ad_source": a["ad_source"],
                "brand": a["brand"],
                "ad_copy": a["ad_copy"],
                "cta": a["cta"],
                "media_paths": a["media_paths"],
            }
            for a in bundle["ads"]
        ],
        "historical_evidence_up_to_as_of": {
            "deliveries": bundle["deliveries"],
            "ad_limits": bundle["ad_limits"],
            "outcome_reports": bundle["outcome_reports"],
            "secondary_reports": bundle["secondary_reports"],
            "ab_tests": bundle["ab_tests"],
            "video_segment_metrics": bundle["video_segment_metrics"],
        },
        "peer_evidence_up_to_as_of": bundle["peer_evidence"],
    }

    return (
        "Analyze the following marketing campaign case and return a single valid JSON object "
        "matching `instructions.required_json_schema` (no markdown fences or extra commentary):\n\n"
        + json.dumps(prompt_payload, indent=2, ensure_ascii=False)
    )


def parse_agent_json_response(raw_text: str) -> dict[str, Any]:
    """Parse and validate the structured JSON decision returned by Gemini."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise InvalidAgentResponseError("Gemini returned an empty response.")

    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError as inner_exc:
                raise InvalidAgentResponseError(
                    f"Failed to parse Gemini response as JSON: {inner_exc}"
                ) from inner_exc
        else:
            raise InvalidAgentResponseError(
                f"Failed to parse Gemini response as JSON: {exc}"
            ) from exc

    if not isinstance(parsed, dict):
        raise InvalidAgentResponseError(
            f"Expected JSON object from Gemini, got {type(parsed).__name__}."
        )

    missing_keys = [key for key in _REQUIRED_AGENT_KEYS if key not in parsed]
    if missing_keys:
        raise InvalidAgentResponseError(
            f"Gemini JSON response missing required keys: {missing_keys}"
        )

    return parsed


def analyze_marketing_case(
    case_id: str,
    client: genai.Client | None = None,
    model: str | None = None,
    include_samples: bool = True,
    include_peers: bool = True,
) -> dict[str, Any]:
    """Retrieve case evidence, run Gemini analysis, and return parsed decision plus token usage."""
    bundle = retrieve_case_evidence(
        case_id,
        include_samples=include_samples,
        include_peers=include_peers,
    )
    prompt = build_case_analysis_prompt(bundle)
    active_client = client if client is not None else create_gemini_client()
    raw_result = generate_gemini_response(
        prompt=prompt,
        client=active_client,
        model=model,
        system_instruction=_AGENT_SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
    )
    decision = parse_agent_json_response(raw_result["text"])
    return {
        "case_id": case_id,
        "model": raw_result["model"],
        "usage": raw_result["usage"],
        "decision": decision,
    }


def _format_ms_timestamp(ms: int) -> str:
    """Format milliseconds into MM:SS or MM:SS.d timestamp string."""
    total_seconds = ms / 1000.0
    minutes = int(total_seconds // 60)
    seconds = total_seconds - (minutes * 60)
    if abs(seconds - round(seconds)) < 1e-6:
        return f"{minutes:02d}:{int(round(seconds)):02d}"
    return f"{minutes:02d}:{seconds:04.1f}"


def _validate_iso_date_str(value: str, field_name: str) -> str:
    """Validate an ISO YYYY-MM-DD date string and return its canonical representation."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty YYYY-MM-DD date string.")
    return parse_iso_date(value).isoformat()


def _latest_outcome_snapshots(
    outcome_conn: sqlite3.Connection,
    delivery_ids: Sequence[str],
    as_of: str | date,
) -> dict[str, dict[str, Any]]:
    """Return latest outcome/funnel snapshots per delivery_id as of the cutoff date."""
    cutoff = parse_iso_date(as_of)
    rows = get_outcome_reports(outcome_conn, delivery_ids, as_of=cutoff)
    by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    all_report_ids: dict[str, list[str]] = {}
    for row in rows:
        did = row["delivery_id"]
        all_report_ids.setdefault(did, []).append(row["report_id"])
        key = (did, row["event"], row["stage"])
        prev = by_key.get(key)
        if prev is None or (row["reported_on"], row["report_id"]) > (
            prev["reported_on"],
            prev["report_id"],
        ):
            by_key[key] = row

    grouped: dict[str, dict[str, Any]] = {
        did: {"funnel": [], "outcomes": [], "report_ids": all_report_ids.get(did, [])}
        for did in delivery_ids
    }
    for (_, _, stage), row in sorted(by_key.items()):
        settles_on = row.get("settles_on")
        count = row.get("count")
        is_pending = count is None or (
            settles_on is not None and parse_iso_date(settles_on) > cutoff
        )
        status = "pending" if is_pending else "confirmed"
        entry = {
            "report_id": row["report_id"],
            "event": row["event"],
            "stage": stage,
            "count": count if status == "confirmed" else None,
            "reported_on": row["reported_on"],
            "settles_on": settles_on,
            "measurement_definition": row.get("measurement_definition"),
            "status": status,
        }
        bucket = "funnel" if stage == "funnel" else "outcomes"
        grouped[row["delivery_id"]][bucket].append(entry)
    return grouped


def _latest_secondary_snapshots(
    secondary_conn: sqlite3.Connection,
    delivery_ids: Sequence[str],
    as_of: str | date,
) -> dict[str, list[dict[str, Any]]]:
    """Return latest secondary metric snapshots per delivery_id as of the cutoff date."""
    cutoff = parse_iso_date(as_of)
    rows = get_secondary_reports(secondary_conn, delivery_ids, as_of=cutoff)
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        key = (row["delivery_id"], row["metric"])
        prev = by_key.get(key)
        if prev is None or (row["reported_on"], row["report_id"]) > (
            prev["reported_on"],
            prev["report_id"],
        ):
            by_key[key] = row

    grouped: dict[str, list[dict[str, Any]]] = {did: [] for did in delivery_ids}
    for _, row in sorted(by_key.items()):
        numerator = row.get("numerator")
        denominator = row.get("denominator")
        settles_on = row.get("settles_on")
        is_pending = numerator is None or (
            settles_on is not None and parse_iso_date(settles_on) > cutoff
        )
        if is_pending:
            status = "pending"
            rate_pct = None
        elif denominator is None or denominator == 0:
            status = "unavailable"
            rate_pct = None
        else:
            status = "confirmed"
            rate_pct = round((numerator / denominator) * 100.0, 4)
        grouped[row["delivery_id"]].append(
            {
                "report_id": row["report_id"],
                "metric": row["metric"],
                "numerator": numerator,
                "denominator": denominator,
                "rate_pct": rate_pct,
                "window_days": row["window_days"],
                "reported_on": row["reported_on"],
                "settles_on": settles_on,
                "status": status,
            }
        )
    return grouped


def _with_conns(conns: dict[str, sqlite3.Connection] | None, fn: Any) -> Any:
    """Run fn with provided read-only connections or an auto-managed connection pool."""
    if conns is not None:
        return fn(conns)
    with dataset_connections() as managed:
        return fn(managed)


def tool_get_campaign_brief(
    campaign_id: str,
    conns: dict[str, sqlite3.Connection] | None = None,
) -> dict[str, Any]:
    """Tool 1: Retrieve the client's campaign brief (objectives, audience, budgets, restrictions)."""
    if not isinstance(campaign_id, str) or not campaign_id.strip():
        return {"error": "campaign_id must be a non-empty string."}
    cid = campaign_id.strip()
    try:
        brief = get_campaign_brief(cid)
    except KeyError:
        return {"error": f"Unknown campaign_id: {cid}", "campaign_id": cid}

    return {
        "campaign_id": brief["campaign_id"],
        "title": brief["title"],
        "file_path": brief["file_path"],
        "target_audience_and_overview": brief["overview"],
        "primary_metric": brief["primary_metric"],
        "qualifying_outcome": brief["qualifying_outcome"],
        "total_budget": brief["total_budget"],
        "testing_allowance": brief["testing_allowance"],
        "decision_deadline": brief["decision_deadline"],
        "secondary_metric_note": (
            "Secondary metric name, operator, and percentage limit are specified per request "
            "in marketing_requests.csv."
        ),
        "raw_markdown": brief["raw_markdown"],
    }


def tool_get_scope_performance(
    scope_id: str,
    as_of: str,
    ad_id: str | None = None,
    conns: dict[str, sqlite3.Connection] | None = None,
) -> dict[str, Any]:
    """Tool 2: Retrieve cutoff-filtered delivery, outcome, and secondary performance for a scope."""
    if not isinstance(scope_id, str) or not scope_id.strip():
        return {"error": "scope_id must be a non-empty string."}
    sid = scope_id.strip()
    try:
        cutoff_str = _validate_iso_date_str(as_of, "as_of")
    except ValueError as exc:
        return {"error": str(exc)}

    ad_filter: str | None = None
    if ad_id is not None and str(ad_id).strip():
        ad_filter = str(ad_id).strip()

    def _run(active: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        scope_row = active["case_scopes"].execute(
            "SELECT * FROM case_scopes WHERE scope_id = ?",
            (sid,),
        ).fetchone()
        if scope_row is None:
            return {"error": f"Unknown scope_id: {sid}", "scope_id": sid}
        scope = dict(scope_row)

        if ad_filter is not None:
            ad_exists = active["ads"].execute(
                "SELECT 1 FROM ads WHERE ad_id = ?",
                (ad_filter,),
            ).fetchone()
            if ad_exists is None:
                return {"error": f"Unknown ad_id: {ad_filter}", "scope_id": sid, "ad_id": ad_filter}
            candidate_ad_ids = [ad_filter]
        else:
            del_ad_rows = active["delivery_report"].execute(
                "SELECT DISTINCT ad_id FROM delivery_report WHERE scope_id = ? ORDER BY ad_id",
                (sid,),
            ).fetchall()
            candidate_ad_ids = [r["ad_id"] for r in del_ad_rows]

        deliveries = get_deliveries(
            active["delivery_report"],
            ad_ids=candidate_ad_ids,
            scope_ids=[sid],
            as_of=cutoff_str,
        )
        delivery_ids = [d["delivery_id"] for d in deliveries]
        outcomes_by_del = _latest_outcome_snapshots(
            active["outcome_reports"], delivery_ids, cutoff_str
        )
        secondary_by_del = _latest_secondary_snapshots(
            active["secondary_reports"], delivery_ids, cutoff_str
        )

        ad_meta_rows: dict[str, dict[str, Any]] = {}
        if candidate_ad_ids:
            ph = _in_clause(candidate_ad_ids)
            for row in active["ads"].execute(
                f"SELECT ad_id, ad_source, brand FROM ads WHERE ad_id IN ({ph})",
                candidate_ad_ids,
            ).fetchall():
                ad_meta_rows[row["ad_id"]] = dict(row)

        delivery_records: list[dict[str, Any]] = []
        by_ad: dict[str, dict[str, Any]] = {}

        for d in deliveries:
            did = d["delivery_id"]
            aid = d["ad_id"]
            impr = d["impressions"]
            clicks = d["clicks"]
            ctr_pct = round((clicks / impr) * 100.0, 4) if impr and impr > 0 else None
            out_info = outcomes_by_del.get(did, {"funnel": [], "outcomes": [], "report_ids": []})
            sec_list = secondary_by_del.get(did, [])

            confirmed_outcomes = [o for o in out_info["outcomes"] if o["status"] == "confirmed"]
            pending_outcomes = [o for o in out_info["outcomes"] if o["status"] == "pending"]
            confirmed_total: int | None = None
            if len(confirmed_outcomes) == 1 and not pending_outcomes:
                confirmed_total = confirmed_outcomes[0]["count"]
            elif confirmed_outcomes and not pending_outcomes:
                confirmed_total = sum(o["count"] for o in confirmed_outcomes if o["count"] is not None)

            cpo_usd: float | None = None
            cpo_status = "unavailable"
            if pending_outcomes and not confirmed_outcomes:
                cpo_status = "pending"
            elif confirmed_total is not None and confirmed_total > 0:
                cpo_usd = round(d["spend_usd"] / confirmed_total, 4)
                cpo_status = "confirmed"

            delivery_records.append(
                {
                    "delivery_id": did,
                    "scope_id": sid,
                    "ad_id": aid,
                    "ad_source": ad_meta_rows.get(aid, {}).get("ad_source"),
                    "brand": ad_meta_rows.get(aid, {}).get("brand"),
                    "delivery_date": d["delivery_date"],
                    "impressions": impr,
                    "clicks": clicks,
                    "ctr_pct": ctr_pct,
                    "interactions": d["interactions"],
                    "video_starts": d["video_starts"],
                    "spend_usd": d["spend_usd"],
                    "confirmed_outcomes": confirmed_total,
                    "cost_per_confirmed_outcome_usd": cpo_usd,
                    "cost_per_confirmed_outcome_status": cpo_status,
                    "outcome_events": out_info["outcomes"],
                    "funnel_events": out_info["funnel"],
                    "pending_outcomes_count": len(pending_outcomes),
                    "secondary_metrics": sec_list,
                }
            )

            agg = by_ad.setdefault(
                aid,
                {
                    "ad_id": aid,
                    "ad_source": ad_meta_rows.get(aid, {}).get("ad_source"),
                    "delivery_ids": [],
                    "spend_usd": 0.0,
                    "impressions": 0,
                    "clicks": 0,
                    "confirmed_outcomes_sum": 0,
                    "has_confirmed_outcome": False,
                    "has_pending_outcome": False,
                },
            )
            agg["delivery_ids"].append(did)
            agg["spend_usd"] = round(agg["spend_usd"] + d["spend_usd"], 4)
            agg["impressions"] += impr
            agg["clicks"] += clicks
            if confirmed_total is not None:
                agg["confirmed_outcomes_sum"] += confirmed_total
                agg["has_confirmed_outcome"] = True
            if pending_outcomes:
                agg["has_pending_outcome"] = True

        ad_summaries: list[dict[str, Any]] = []
        for aid, agg in sorted(by_ad.items()):
            conf_out = agg["confirmed_outcomes_sum"] if agg["has_confirmed_outcome"] else None
            agg_cpo = (
                round(agg["spend_usd"] / conf_out, 4)
                if conf_out is not None and conf_out > 0 and not agg["has_pending_outcome"]
                else None
            )
            ad_summaries.append(
                {
                    "ad_id": aid,
                    "ad_source": agg["ad_source"],
                    "delivery_ids": agg["delivery_ids"],
                    "total_spend_usd": agg["spend_usd"],
                    "total_impressions": agg["impressions"],
                    "total_clicks": agg["clicks"],
                    "ctr_pct": (
                        round((agg["clicks"] / agg["impressions"]) * 100.0, 4)
                        if agg["impressions"] > 0
                        else None
                    ),
                    "confirmed_outcomes": conf_out,
                    "has_pending_outcomes": agg["has_pending_outcome"],
                    "cost_per_confirmed_outcome_usd": agg_cpo,
                }
            )

        return {
            "scope": scope,
            "as_of": cutoff_str,
            "deliveries_count": len(delivery_records),
            "deliveries": delivery_records,
            "ad_summaries": ad_summaries,
        }

    return _with_conns(conns, _run)


def tool_get_ad_limits(
    scope_id: str,
    ad_id: str,
    as_of: str,
    conns: dict[str, sqlite3.Connection] | None = None,
) -> dict[str, Any]:
    """Tool 3: Retrieve latest applicable scope/ad limits with effective_on & reported_on <= as_of."""
    if not isinstance(scope_id, str) or not scope_id.strip():
        return {"error": "scope_id must be a non-empty string."}
    if not isinstance(ad_id, str) or not ad_id.strip():
        return {"error": "ad_id must be a non-empty string."}
    sid = scope_id.strip()
    aid = ad_id.strip()
    try:
        cutoff_str = _validate_iso_date_str(as_of, "as_of")
    except ValueError as exc:
        return {"error": str(exc)}
    cutoff = parse_iso_date(cutoff_str)

    def _run(active: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        scope_row = active["case_scopes"].execute(
            "SELECT scope_id, case_id, eligible, max_spend_usd FROM case_scopes WHERE scope_id = ?",
            (sid,),
        ).fetchone()
        if scope_row is None:
            return {"error": f"Unknown scope_id: {sid}", "scope_id": sid, "ad_id": aid}

        ad_row = active["ads"].execute(
            "SELECT ad_id, campaign_id, ad_source FROM ads WHERE ad_id = ?",
            (aid,),
        ).fetchone()
        if ad_row is None:
            return {"error": f"Unknown ad_id: {aid}", "scope_id": sid, "ad_id": aid}

        reported_rows = get_ad_limits(active["ad_limits"], [aid], [sid], as_of=cutoff_str)
        applicable = [
            r for r in reported_rows if _is_on_or_before(r.get("effective_on"), cutoff)
        ]
        applicable.sort(
            key=lambda r: (r["effective_on"], r["reported_on"], r["limit_id"]),
            reverse=True,
        )
        latest = applicable[0] if applicable else None

        scope_max = scope_row["max_spend_usd"]
        scope_eligible = scope_row["eligible"]
        ad_max = latest["max_spend_usd"] if latest else None

        effective_cap: float | None = None
        if scope_eligible == 0:
            effective_cap = 0.0
        elif scope_max is not None and ad_max is not None:
            effective_cap = min(scope_max, ad_max)
        elif ad_max is not None:
            effective_cap = ad_max
        elif scope_max is not None:
            effective_cap = scope_max

        return {
            "scope_id": sid,
            "ad_id": aid,
            "ad_source": ad_row["ad_source"],
            "as_of": cutoff_str,
            "scope_eligible": scope_eligible,
            "scope_max_spend_usd": scope_max,
            "ad_limit_id": latest["limit_id"] if latest else None,
            "ad_max_spend_usd": ad_max,
            "remaining_capacity": latest["remaining_capacity"] if latest else None,
            "effective_on": latest["effective_on"] if latest else None,
            "reported_on": latest["reported_on"] if latest else None,
            "restriction_reason": latest["reason"] if latest else None,
            "effective_spend_cap_usd": effective_cap,
            "applicable_records_count": len(applicable),
            "excluded_future_effective_count": len(reported_rows) - len(applicable),
        }

    return _with_conns(conns, _run)


def tool_get_creative_details(
    ad_id: str,
    conns: dict[str, sqlite3.Connection] | None = None,
) -> dict[str, Any]:
    """Tool 4: Retrieve copy, CTA, brand, ad_source, and resolved media paths for an ad."""
    if not isinstance(ad_id, str) or not ad_id.strip():
        return {"error": "ad_id must be a non-empty string."}
    aid = ad_id.strip()

    def _run(active: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        row = active["ads"].execute(
            "SELECT * FROM ads WHERE ad_id = ?",
            (aid,),
        ).fetchone()
        if row is None:
            return {"error": f"Unknown ad_id: {aid}", "ad_id": aid}
        item = dict(row)
        rel_paths = parse_media_paths(item.get("media_path"))
        resolved_paths: list[str] = []
        missing_paths: list[str] = []
        media_types: list[str] = []
        for rel in rel_paths:
            full = (DATASET_DIR / rel).resolve()
            if full.exists():
                resolved_paths.append(str(full))
            else:
                missing_paths.append(rel)
            ext = Path(rel).suffix.lower()
            if ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
                media_types.append("image")
            elif ext in (".mp4", ".mov", ".webm", ".avi"):
                media_types.append("video")
            else:
                media_types.append("unknown")

        if not rel_paths:
            creative_format = "text_only"
        elif len(rel_paths) > 1 and all(t == "image" for t in media_types):
            creative_format = "carousel_images"
        elif len(rel_paths) == 1 and media_types[0] == "image":
            creative_format = "single_image"
        elif len(rel_paths) == 1 and media_types[0] == "video":
            creative_format = "video"
        else:
            creative_format = "mixed_media"

        return {
            "ad_id": item["ad_id"],
            "campaign_id": item["campaign_id"],
            "brand": item["brand"],
            "ad_source": item["ad_source"],
            "ad_copy": item["ad_copy"],
            "cta": item["cta"],
            "creative_format": creative_format,
            "media_paths": rel_paths,
            "resolved_media_paths": resolved_paths,
            "missing_media_paths": missing_paths,
            "media_types": media_types,
        }

    return _with_conns(conns, _run)


_MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


def tool_inspect_creative(
    ad_id: str,
    client: genai.Client | None = None,
    model: str | None = None,
    conns: dict[str, sqlite3.Connection] | None = None,
    cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Tool 5: Inspect actual image or video bytes for an ad using Gemini multimodal input."""
    if not isinstance(ad_id, str) or not ad_id.strip():
        return {"error": "ad_id must be a non-empty string."}
    aid = ad_id.strip()
    if cache is not None and aid in cache:
        return cache[aid]

    details = tool_get_creative_details(aid, conns=conns)
    if "error" in details:
        return details

    if not details["media_paths"]:
        result = {
            "ad_id": aid,
            "creative_format": "text_only",
            "media_paths": [],
            "ad_copy": details["ad_copy"],
            "cta": details["cta"],
            "observations": None,
            "note": "Text-only ad; no image or video asset attached.",
        }
        if cache is not None:
            cache[aid] = result
        return result

    if details["missing_media_paths"] and not details["resolved_media_paths"]:
        return {
            "ad_id": aid,
            "creative_format": details["creative_format"],
            "media_paths": details["media_paths"],
            "missing_media_paths": details["missing_media_paths"],
            "error": "All referenced media files are missing on disk.",
        }

    parts: list[Any] = []
    inspected_files: list[str] = []
    has_video = False
    for idx, full_path_str in enumerate(details["resolved_media_paths"]):
        full_path = Path(full_path_str)
        ext = full_path.suffix.lower()
        mime = _MIME_BY_EXT.get(ext)
        if mime is None:
            continue
        if mime.startswith("video/"):
            has_video = True
        if len(details["resolved_media_paths"]) > 1:
            parts.append(f"Asset {idx + 1} ({details['media_paths'][idx]}):")
        parts.append(genai_types.Part.from_bytes(data=full_path.read_bytes(), mime_type=mime))
        inspected_files.append(details["media_paths"][idx])

    if not parts:
        return {
            "ad_id": aid,
            "creative_format": details["creative_format"],
            "media_paths": details["media_paths"],
            "error": "No supported image or video MIME types found for media assets.",
        }

    if has_video:
        instruction = (
            "Inspect the attached video creative carefully. Report ONLY what is visually or audibly "
            "present in the video. Do NOT invent observations and do NOT claim any visual feature "
            "caused better performance. Return valid JSON with keys: "
            "opening_hook (object with timestamp_range and description), "
            "scene_sequence (list of {timestamp_range, visual_description, on_screen_or_audio_text}), "
            "product_first_appearance_timestamp (string or null), "
            "main_message (string), "
            "cta_appearance ({text, timestamp_range} or null), "
            "key_visual_changes (list of strings), "
            "visible_text (list of strings), "
            "alignment_with_ad_copy (string)."
        )
    else:
        instruction = (
            "Inspect the attached image creative(s) carefully. Report ONLY what is visually present. "
            "Do NOT invent details and do NOT claim any visual feature caused better performance. "
            "Return valid JSON with keys: "
            "product_visibility (string), "
            "visual_composition (string), "
            "visible_text_in_image (list of strings), "
            "people_objects_background (string), "
            "visual_clarity (string), "
            "alignment_with_ad_copy (string), "
            "notable_visual_details (list of strings)."
        )

    context_text = (
        f"{instruction}\n\n"
        f"Metadata for reference only:\n"
        f"- ad_id: {aid}\n"
        f"- brand: {details['brand']}\n"
        f"- ad_copy: {details['ad_copy']}\n"
        f"- cta: {details['cta']}\n"
    )
    contents = [*parts, context_text]

    active_client = client if client is not None else create_gemini_client()
    selected_model = model if model is not None else select_free_tier_gemini_model(active_client)
    response = _call_with_rate_limit_retry(
        lambda: active_client.models.generate_content(
            model=selected_model,
            contents=contents,
            config=genai_types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
            ),
        )
    )

    raw_text = (getattr(response, "text", None) or "").strip()
    try:
        observations: Any = json.loads(raw_text)
    except json.JSONDecodeError:
        observations = {"raw_description": raw_text}

    usage_meta = getattr(response, "usage_metadata", None)
    usage = {
        "input_tokens": getattr(usage_meta, "prompt_token_count", None) if usage_meta else None,
        "output_tokens": (
            getattr(usage_meta, "candidates_token_count", None) if usage_meta else None
        ),
        "total_tokens": getattr(usage_meta, "total_token_count", None) if usage_meta else None,
    }

    result = {
        "ad_id": aid,
        "brand": details["brand"],
        "creative_format": details["creative_format"],
        "media_paths_inspected": inspected_files,
        "missing_media_paths": details["missing_media_paths"],
        "ad_copy": details["ad_copy"],
        "cta": details["cta"],
        "model": selected_model,
        "observations": observations,
        "usage": usage,
    }
    if cache is not None:
        cache[aid] = result
    return result


def tool_get_ab_test_evidence(
    case_id: str,
    as_of: str,
    conns: dict[str, sqlite3.Connection] | None = None,
) -> dict[str, Any]:
    """Tool 6: Retrieve cutoff-filtered A/B comparisons and pooled arm metrics for a case_id."""
    if not isinstance(case_id, str) or not case_id.strip():
        return {"error": "case_id must be a non-empty string."}
    cid = case_id.strip()
    try:
        cutoff_str = _validate_iso_date_str(as_of, "as_of")
    except ValueError as exc:
        return {"error": str(exc)}

    def _run(active: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        scopes = get_scopes_for_case(active["case_scopes"], cid)
        if not scopes:
            return {"error": f"Unknown case_id or no scopes found: {cid}", "case_id": cid}
        scope_ids = [s["scope_id"] for s in scopes]

        scope_ph = _in_clause(scope_ids)
        del_rows = active["delivery_report"].execute(
            f"SELECT * FROM delivery_report "
            f"WHERE scope_id IN ({scope_ph}) AND delivery_date <= ? "
            f"ORDER BY delivery_id",
            [*scope_ids, cutoff_str],
        ).fetchall()
        deliveries_by_id = {r["delivery_id"]: dict(r) for r in del_rows}
        delivery_ids = list(deliveries_by_id.keys())
        if not delivery_ids:
            return {"case_id": cid, "as_of": cutoff_str, "comparisons": []}

        ab_rows = get_ab_tests(active["ab_tests"], delivery_ids, as_of=cutoff_str)
        if not ab_rows:
            return {"case_id": cid, "as_of": cutoff_str, "comparisons": []}

        all_ab_dids = sorted({r["delivery_id"] for r in ab_rows})
        missing_dids = [did for did in all_ab_dids if did not in deliveries_by_id]
        if missing_dids:
            m_ph = _in_clause(missing_dids)
            for r in active["delivery_report"].execute(
                f"SELECT * FROM delivery_report WHERE delivery_id IN ({m_ph}) AND delivery_date <= ?",
                [*missing_dids, cutoff_str],
            ).fetchall():
                deliveries_by_id[r["delivery_id"]] = dict(r)

        outcomes_by_del = _latest_outcome_snapshots(
            active["outcome_reports"], all_ab_dids, cutoff_str
        )
        secondary_by_del = _latest_secondary_snapshots(
            active["secondary_reports"], all_ab_dids, cutoff_str
        )

        by_comp: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for row in ab_rows:
            by_comp.setdefault(row["comparison_id"], {}).setdefault(row["arm_id"], []).append(row)

        comparisons: list[dict[str, Any]] = []
        for comp_id, arm_map in sorted(by_comp.items()):
            arms_out: list[dict[str, Any]] = []
            comp_complete = len(arm_map) >= 2
            for arm_id, arm_rows in sorted(arm_map.items()):
                arm_dids = [r["delivery_id"] for r in arm_rows]
                arm_deliveries = [deliveries_by_id[did] for did in arm_dids if did in deliveries_by_id]
                total_spend = round(sum(d["spend_usd"] for d in arm_deliveries), 4)
                total_impr = sum(d["impressions"] for d in arm_deliveries)
                total_clicks = sum(d["clicks"] for d in arm_deliveries)

                delivery_outcomes: list[dict[str, Any]] = []
                delivery_secondaries: list[dict[str, Any]] = []
                confirmed_counts: list[int] = []
                any_outcome_pending = False
                sec_num_sum = 0
                sec_den_sum = 0
                any_sec_pending = False
                sec_metric_name: str | None = None

                for did in arm_dids:
                    o_info = outcomes_by_del.get(did, {"outcomes": []})
                    for o in o_info["outcomes"]:
                        delivery_outcomes.append({"delivery_id": did, **o})
                        if o["status"] == "confirmed" and o["count"] is not None:
                            confirmed_counts.append(o["count"])
                        elif o["status"] == "pending":
                            any_outcome_pending = True
                    for s in secondary_by_del.get(did, []):
                        delivery_secondaries.append({"delivery_id": did, **s})
                        sec_metric_name = s["metric"]
                        if s["status"] == "confirmed" and s["numerator"] is not None and s["denominator"]:
                            sec_num_sum += s["numerator"]
                            sec_den_sum += s["denominator"]
                        else:
                            any_sec_pending = True

                pooled_outcomes = (
                    sum(confirmed_counts)
                    if confirmed_counts and not any_outcome_pending and len(confirmed_counts) == len(arm_dids)
                    else None
                )
                pooled_cpo = (
                    round(total_spend / pooled_outcomes, 4)
                    if pooled_outcomes is not None and pooled_outcomes > 0
                    else None
                )
                pooled_sec_rate = (
                    round((sec_num_sum / sec_den_sum) * 100.0, 4)
                    if not any_sec_pending and sec_den_sum > 0 and delivery_secondaries
                    else None
                )
                if any_outcome_pending or any_sec_pending:
                    arm_status = "pending"
                    comp_complete = False
                elif pooled_outcomes is not None:
                    arm_status = "settled"
                else:
                    arm_status = "incomplete"
                    comp_complete = False

                arms_out.append(
                    {
                        "arm_id": arm_id,
                        "delivery_ids": arm_dids,
                        "ad_ids": sorted({d["ad_id"] for d in arm_deliveries}),
                        "scope_ids": sorted({d["scope_id"] for d in arm_deliveries}),
                        "assignment_method": arm_rows[0]["assignment_method"],
                        "changed_element": arm_rows[0]["changed_element"],
                        "held_fixed": arm_rows[0]["held_fixed"],
                        "reported_on": arm_rows[0]["reported_on"],
                        "settlement_status": arm_status,
                        "pooled_spend_usd": total_spend,
                        "pooled_impressions": total_impr,
                        "pooled_clicks": total_clicks,
                        "pooled_confirmed_outcomes": pooled_outcomes,
                        "pooled_cost_per_outcome_usd": pooled_cpo,
                        "pooled_secondary_metric": sec_metric_name,
                        "pooled_secondary_numerator": sec_num_sum if not any_sec_pending else None,
                        "pooled_secondary_denominator": sec_den_sum if sec_den_sum > 0 else None,
                        "pooled_secondary_rate_pct": pooled_sec_rate,
                        "delivery_outcomes": delivery_outcomes,
                        "delivery_secondary_metrics": delivery_secondaries,
                    }
                )

            comparisons.append(
                {
                    "comparison_id": comp_id,
                    "comparison_status": "completed" if comp_complete else "incomplete_or_pending",
                    "arms_count": len(arms_out),
                    "arms": arms_out,
                    "causation_note": (
                        "Attribute a difference to a single element only when changed_element "
                        "isolates that single variable and all other dimensions are held fixed."
                    ),
                }
            )

        return {"case_id": cid, "as_of": cutoff_str, "comparisons": comparisons}

    return _with_conns(conns, _run)


def tool_get_video_segment_evidence(
    scope_id: str,
    ad_id: str,
    as_of: str,
    conns: dict[str, sqlite3.Connection] | None = None,
) -> dict[str, Any]:
    """Tool 7: Retrieve cutoff-filtered video segment retention and CTA click metrics."""
    if not isinstance(scope_id, str) or not scope_id.strip():
        return {"error": "scope_id must be a non-empty string."}
    if not isinstance(ad_id, str) or not ad_id.strip():
        return {"error": "ad_id must be a non-empty string."}
    sid = scope_id.strip()
    aid = ad_id.strip()
    try:
        cutoff_str = _validate_iso_date_str(as_of, "as_of")
    except ValueError as exc:
        return {"error": str(exc)}

    def _run(active: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        if active["case_scopes"].execute("SELECT 1 FROM case_scopes WHERE scope_id = ?", (sid,)).fetchone() is None:
            return {"error": f"Unknown scope_id: {sid}", "scope_id": sid, "ad_id": aid}
        if active["ads"].execute("SELECT 1 FROM ads WHERE ad_id = ?", (aid,)).fetchone() is None:
            return {"error": f"Unknown ad_id: {aid}", "scope_id": sid, "ad_id": aid}

        deliveries = get_deliveries(
            active["delivery_report"], ad_ids=[aid], scope_ids=[sid], as_of=cutoff_str
        )
        delivery_ids = [d["delivery_id"] for d in deliveries]
        seg_rows = get_video_segment_metrics(
            active["video_segment_metrics"], delivery_ids, as_of=cutoff_str
        )

        segments = []
        for row in seg_rows:
            starts = row["playbacks_at_start"]
            ends = row["playbacks_at_end"]
            segments.append(
                {
                    "segment_report_id": row["segment_report_id"],
                    "delivery_id": row["delivery_id"],
                    "segment_start_ms": row["segment_start_ms"],
                    "segment_end_ms": row["segment_end_ms"],
                    "timestamp_range": (
                        f"{_format_ms_timestamp(row['segment_start_ms'])}–"
                        f"{_format_ms_timestamp(row['segment_end_ms'])}"
                    ),
                    "playbacks_at_start": starts,
                    "playbacks_at_end": ends,
                    "retention_pct": round((ends / starts) * 100.0, 2) if starts > 0 else None,
                    "cta_clicks": row["cta_clicks"],
                    "reported_on": row["reported_on"],
                }
            )

        return {
            "scope_id": sid,
            "ad_id": aid,
            "as_of": cutoff_str,
            "delivery_ids": delivery_ids,
            "segments": segments,
        }

    return _with_conns(conns, _run)


def tool_get_peer_benchmarks(
    case_id: str,
    as_of: str,
    conns: dict[str, sqlite3.Connection] | None = None,
) -> dict[str, Any]:
    """Tool 8: Retrieve cutoff-filtered peer ads, scopes, and benchmark metrics for a case_id."""
    if not isinstance(case_id, str) or not case_id.strip():
        return {"error": "case_id must be a non-empty string."}
    cid = case_id.strip()
    try:
        cutoff_str = _validate_iso_date_str(as_of, "as_of")
    except ValueError as exc:
        return {"error": str(exc)}

    try:
        req = get_marketing_request(cid, include_samples=True)
    except KeyError:
        return {"error": f"Unknown case_id: {cid}", "case_id": cid}

    campaign_id = req["campaign_id"]

    def _run(active: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        ads = get_ads_for_campaign(active["ads"], campaign_id, include_peers=True)
        peer_ads = [a for a in ads if a["ad_source"] == "peer"]
        if not peer_ads:
            return {
                "case_id": cid,
                "campaign_id": campaign_id,
                "as_of": cutoff_str,
                "fundable": False,
                "peer_benchmarks": [],
            }

        peer_ad_ids = [a["ad_id"] for a in peer_ads]
        peer_deliveries, peer_scopes = get_peer_deliveries_and_scopes(
            active["delivery_report"], active["case_scopes"], peer_ad_ids, as_of=cutoff_str
        )
        scope_map = {s["scope_id"]: s for s in peer_scopes}
        ad_map = {a["ad_id"]: a for a in peer_ads}
        peer_dids = [d["delivery_id"] for d in peer_deliveries]
        outcomes_by_del = _latest_outcome_snapshots(
            active["outcome_reports"], peer_dids, cutoff_str
        )
        secondary_by_del = _latest_secondary_snapshots(
            active["secondary_reports"], peer_dids, cutoff_str
        )

        benchmarks: list[dict[str, Any]] = []
        for d in peer_deliveries:
            did = d["delivery_id"]
            aid = d["ad_id"]
            ad_info = ad_map.get(aid, {})
            scope_info = scope_map.get(d["scope_id"], {})
            out_info = outcomes_by_del.get(did, {"funnel": [], "outcomes": []})
            sec_list = secondary_by_del.get(did, [])

            confirmed_out = sum(
                o["count"] for o in out_info["outcomes"] if o["status"] == "confirmed" and o["count"] is not None
            )
            cpo = round(d["spend_usd"] / confirmed_out, 4) if confirmed_out > 0 else None

            benchmarks.append(
                {
                    "ad_id": aid,
                    "ad_source": "peer",
                    "fundable": False,
                    "brand": ad_info.get("brand"),
                    "campaign_id": campaign_id,
                    "creative": {
                        "ad_copy": ad_info.get("ad_copy"),
                        "cta": ad_info.get("cta"),
                        "media_paths": ad_info.get("media_paths", []),
                    },
                    "scope": {
                        "scope_id": scope_info.get("scope_id"),
                        "country": scope_info.get("country"),
                        "region": scope_info.get("region"),
                        "audience": scope_info.get("audience"),
                        "platform": scope_info.get("platform"),
                        "channel": scope_info.get("channel"),
                        "device": scope_info.get("device"),
                        "os": scope_info.get("os"),
                        "language": scope_info.get("language"),
                        "age_band": scope_info.get("age_band"),
                    },
                    "delivery": {
                        "delivery_id": did,
                        "delivery_date": d["delivery_date"],
                        "impressions": d["impressions"],
                        "clicks": d["clicks"],
                        "interactions": d["interactions"],
                        "video_starts": d["video_starts"],
                        "spend_usd": d["spend_usd"],
                    },
                    "outcome_events": out_info["outcomes"],
                    "funnel_events": out_info["funnel"],
                    "cost_per_confirmed_outcome_usd": cpo,
                    "secondary_metrics": sec_list,
                }
            )

        return {
            "case_id": cid,
            "campaign_id": campaign_id,
            "as_of": cutoff_str,
            "fundable": False,
            "client_objective": req["objective"],
            "client_success_event": req["success_event"],
            "client_secondary_metric": req["secondary_metric"],
            "comparability_rule": (
                "Peer ads are benchmarks only and must NEVER receive client budget allocations. "
                "Use peer metrics as benchmarks only when objective, audience, and measurement "
                "window are comparable."
            ),
            "peer_benchmarks": benchmarks,
        }

    return _with_conns(conns, _run)


def build_agent_tools(
    conns: dict[str, sqlite3.Connection],
    client: genai.Client | None = None,
    model: str | None = None,
    creative_cache: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[Any], list[dict[str, Any]]]:
    """Build the 8 Gemini-callable tool functions sharing read-only DB connections and tracing."""
    cache = creative_cache if creative_cache is not None else {}
    trace: list[dict[str, Any]] = []

    def _record(name: str, args: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
        trace.append(
            {
                "tool": name,
                "args": args,
                "has_error": "error" in res,
                "result": res,
            }
        )
        return res

    def get_campaign_brief(campaign_id: str) -> dict[str, Any]:
        """Retrieve the full client campaign brief by campaign_id."""
        return _record(
            "get_campaign_brief",
            {"campaign_id": campaign_id},
            tool_get_campaign_brief(campaign_id, conns=conns),
        )

    def get_scope_performance(
        scope_id: str,
        as_of: str,
        ad_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Retrieve cutoff-filtered deliveries, outcomes, and secondary metrics for a scope."""
        return _record(
            "get_scope_performance",
            {"scope_id": scope_id, "as_of": as_of, "ad_id": ad_id},
            tool_get_scope_performance(scope_id, as_of, ad_id=ad_id, conns=conns),
        )

    def get_ad_limits(scope_id: str, ad_id: str, as_of: str) -> dict[str, Any]:
        """Retrieve the latest applicable scope and ad spending limits (effective_on & reported_on <= as_of)."""
        return _record(
            "get_ad_limits",
            {"scope_id": scope_id, "ad_id": ad_id, "as_of": as_of},
            tool_get_ad_limits(scope_id, ad_id, as_of, conns=conns),
        )

    def get_creative_details(ad_id: str) -> dict[str, Any]:
        """Retrieve copy, CTA, brand, ad_source, format, and media paths for an ad."""
        return _record(
            "get_creative_details",
            {"ad_id": ad_id},
            tool_get_creative_details(ad_id, conns=conns),
        )

    def inspect_creative(ad_id: str) -> dict[str, Any]:
        """Inspect actual image or video bytes for an ad when visual details could change the decision."""
        return _record(
            "inspect_creative",
            {"ad_id": ad_id},
            tool_inspect_creative(
                ad_id, client=client, model=model, conns=conns, cache=cache
            ),
        )

    def get_ab_test_evidence(case_id: str, as_of: str) -> dict[str, Any]:
        """Retrieve completed or pending A/B comparison designs and pooled arm results for case_id."""
        return _record(
            "get_ab_test_evidence",
            {"case_id": case_id, "as_of": as_of},
            tool_get_ab_test_evidence(case_id, as_of, conns=conns),
        )

    def get_video_segment_evidence(scope_id: str, ad_id: str, as_of: str) -> dict[str, Any]:
        """Retrieve timestamped video segment retention and CTA clicks for an ad in a scope."""
        return _record(
            "get_video_segment_evidence",
            {"scope_id": scope_id, "ad_id": ad_id, "as_of": as_of},
            tool_get_video_segment_evidence(scope_id, ad_id, as_of, conns=conns),
        )

    def get_peer_benchmarks(case_id: str, as_of: str) -> dict[str, Any]:
        """Retrieve non-fundable competitor/peer benchmark deliveries and creatives for case_id."""
        return _record(
            "get_peer_benchmarks",
            {"case_id": case_id, "as_of": as_of},
            tool_get_peer_benchmarks(case_id, as_of, conns=conns),
        )

    return [
        get_campaign_brief,
        get_scope_performance,
        get_ad_limits,
        get_creative_details,
        inspect_creative,
        get_ab_test_evidence,
        get_video_segment_evidence,
        get_peer_benchmarks,
    ], trace


_OUTPUT_JSON_SCHEMA: dict[str, Any] = {
    "case_id": "string",
    "objective_interpretation": {
        "primary_objective": "string",
        "success_event": "string",
        "secondary_constraint": "string",
        "budget_usd": "number",
        "as_of": "YYYY-MM-DD",
        "key_rules": ["string"],
    },
    "evidence_based_findings": [
        {
            "ad_variant_id": "string",
            "scope_id": "string",
            "delivery_id": "string or null",
            "summary": "string",
            "source_ids": ["string"],
        }
    ],
    "allocations": [
        {
            "ad_variant_id": "string",
            "scope": {"scope_id": "string"},
            "allocation_usd": "number",
        }
    ],
    "unallocated_budget_usd": "number",
    "decision_metrics": [
        {
            "ad_variant_id": "string",
            "scope": {"scope_id": "string"},
            "spend_usd": "number or null",
            "qualifying_outcomes": "number or null",
            "primary": {
                "name": "cost_per_outcome|net_value|max_confirmed_outcomes (MUST match request objective)",
                "value": "number or null",
                "unit": "string",
                "status": "confirmed|pending|unavailable|partial_window|projected",
            },
            "secondary": {
                "name": "string",
                "value": "number or null",
                "unit": "string",
                "status": "confirmed|pending|unavailable|partial_window|projected",
                "operator": "<=|>=",
                "limit": "number",
                "meets_limit": "boolean or null",
            },
        }
    ],
    "creative_recommendations": [
        {
            "ad_variant_id": "string or null",
            "element": "string",
            "reference": "string or null",
            "proposed_change": "string",
            "reason": "string",
            "source_id": "string or null",
        }
    ],
    "comparisons": [
        {
            "status": "analyzed|proposed",
            "comparison_id": "string or null (MUST be real ab_tests.comparison_id when status == analyzed; MUST be null when status == proposed)",
            "arms": ["string"],
            "varied": ["string"],
            "held_fixed": ["string"],
            "finding": "string (when status == analyzed)",
            "decision_rule": "string (when status == proposed)",
            "estimated_cost_usd": "number (optional, include when request specifies test prices)",
            "available_for_test_usd": "number (optional, include when request specifies test prices)",
            "fits_budget": "boolean (optional, include when request specifies test prices)",
            "fits_deadline": "boolean (optional, include when request specifies test timing/deadline)",
        }
    ],
    "evidence_refs": [{"source_id": "string", "detail": "string"}],
    "rationale": "string",
}

_TOOL_DESCRIPTIONS: list[dict[str, str]] = [
    {
        "name": "get_campaign_brief",
        "arguments": "campaign_id: str",
        "retrieves": "Client campaign objectives, primary metric, qualifying outcome, total budget, testing allowance, and decision deadline.",
    },
    {
        "name": "get_scope_performance",
        "arguments": "scope_id: str, as_of: str, ad_id: Optional[str] = None",
        "retrieves": "Scope eligibility/metadata plus cutoff-filtered deliveries, impressions, clicks, CTR, interactions, video_starts, spend, latest confirmed/pending outcomes, cost per confirmed outcome, and latest secondary metric rates/settlement status.",
    },
    {
        "name": "get_ad_limits",
        "arguments": "scope_id: str, ad_id: str, as_of: str",
        "retrieves": "Scope spend cap, latest applicable ad spend cap and remaining capacity (enforcing BOTH effective_on <= as_of AND reported_on <= as_of), and restriction reason.",
    },
    {
        "name": "get_creative_details",
        "arguments": "ad_id: str",
        "retrieves": "Ad copy, CTA, brand, ad_source, creative format, and resolved media file paths (including multi-line carousels).",
    },
    {
        "name": "inspect_creative",
        "arguments": "ad_id: str",
        "retrieves": "Grounded multimodal visual/video observations from the actual image or video bytes (use when visual/video details could change funding, creative edits, or test proposals).",
    },
    {
        "name": "get_ab_test_evidence",
        "arguments": "case_id: str, as_of: str",
        "retrieves": "Cutoff-filtered A/B comparisons, arm assignments, varied/held-fixed elements, pooled delivery metrics, and settlement status.",
    },
    {
        "name": "get_video_segment_evidence",
        "arguments": "scope_id: str, ad_id: str, as_of: str",
        "retrieves": "Cutoff-filtered video playback retention and CTA clicks by timestamp window (MM:SS).",
    },
    {
        "name": "get_peer_benchmarks",
        "arguments": "case_id: str, as_of: str",
        "retrieves": "Cutoff-filtered non-fundable peer/competitor ads, scopes, creatives, and benchmark performance.",
    },
]


def build_tool_agent_prompt(
    request: dict[str, Any],
    scopes: Sequence[dict[str, Any]],
) -> str:
    """Build the initial case prompt for the tool-using Gemini marketing agent."""
    payload = {
        "request": request,
        "case_scopes_overview": [
            {
                "scope_id": s["scope_id"],
                "country": s["country"],
                "region": s["region"],
                "audience": s["audience"],
                "platform": s["platform"],
                "channel": s["channel"],
                "device": s["device"],
                "os": s["os"],
                "language": s["language"],
                "age_band": s["age_band"],
                "eligible": s["eligible"],
                "max_spend_usd": s["max_spend_usd"],
            }
            for s in scopes
        ],
        "available_tools": _TOOL_DESCRIPTIONS,
        "required_json_schema": _OUTPUT_JSON_SCHEMA,
    }
    return (
        "Solve this marketing request by calling only the tools needed to establish the facts as of "
        f"`{request['as_of']}`, then return a single valid JSON object matching `required_json_schema`:\n\n"
        + json.dumps(payload, indent=2, ensure_ascii=False)
    )


def build_approach_a_prompt(bundle: dict[str, Any]) -> str:
    """Approach A (Full Initial Context): preload brief, scopes, ads, and cutoff-filtered evidence."""
    req = bundle["request"]
    brief = bundle["brief"]
    eligible_scopes = [s for s in bundle["scopes"] if s.get("eligible") == 1]
    ineligible_scopes = [s for s in bundle["scopes"] if s.get("eligible") != 1]
    campaign_ads = [
        {
            "ad_id": a["ad_id"],
            "ad_source": a["ad_source"],
            "brand": a["brand"],
            "ad_copy": a["ad_copy"],
            "cta": a["cta"],
            "media_paths": a["media_paths"],
        }
        for a in bundle["ads"]
        if a.get("ad_source") == "campaign"
    ]
    peer_ads = [
        {
            "ad_id": a["ad_id"],
            "ad_source": a["ad_source"],
            "brand": a["brand"],
            "ad_copy": a["ad_copy"],
            "cta": a["cta"],
            "media_paths": a["media_paths"],
        }
        for a in bundle["ads"]
        if a.get("ad_source") != "campaign"
    ]

    payload = {
        "context_strategy": "APPROACH_A_FULL_INITIAL_CONTEXT",
        "request": req,
        "objectives_and_constraints": {
            "primary_objective": req["objective"],
            "success_event": req["success_event"],
            "outcome_value_usd": req["outcome_value_usd"],
            "incentive_cost_usd": req["incentive_cost_usd"],
            "secondary_metric": req["secondary_metric"],
            "secondary_operator": req["secondary_operator"],
            "secondary_limit_pct": req["secondary_limit_pct"],
            "budget_usd": req["budget_usd"],
            "as_of": req["as_of"],
            "decision_deadline": req["decision_deadline"],
            "rules": {
                "null_and_pending_handling": "Preserve NULL/unavailable/pending status; never convert unknown/pending numerators to 0 or confirmed.",
                "as_of_cutoff": f"Only evidence reported on or before {req['as_of']} (and ad limits effective on or before {req['as_of']}) is included or valid.",
                "peer_ad_restriction": "peer_ads_benchmarks_only and peer_evidence_up_to_as_of are benchmarks ONLY; NEVER allocate client budget to peer ads.",
                "net_value_definition": "net_value = confirmed_outcomes * (outcome_value_usd - incentive_cost_usd) - spend_usd (total USD contribution, never an ROI ratio).",
            },
        },
        "campaign_brief": {
            "campaign_id": brief["campaign_id"],
            "title": brief["title"],
            "overview": brief["overview"],
            "primary_metric": brief["primary_metric"],
            "qualifying_outcome": brief["qualifying_outcome"],
            "total_budget": brief["total_budget"],
            "testing_allowance": brief["testing_allowance"],
            "decision_deadline": brief["decision_deadline"],
        },
        "eligible_scopes": eligible_scopes,
        "ineligible_scopes": ineligible_scopes,
        "campaign_ads": campaign_ads,
        "peer_ads_benchmarks_only": peer_ads,
        "initial_historical_evidence_up_to_as_of": {
            "deliveries": bundle["deliveries"],
            "ad_limits": bundle["ad_limits"],
            "outcome_reports": bundle["outcome_reports"],
            "secondary_reports": bundle["secondary_reports"],
            "ab_tests": bundle["ab_tests"],
            "video_segment_metrics": bundle["video_segment_metrics"],
            "peer_evidence_up_to_as_of": bundle.get("peer_evidence", []),
        },
        "available_tools": _TOOL_DESCRIPTIONS,
        "tool_guidance": (
            "Full cutoff-filtered initial evidence is provided above. You STILL have all 8 tools available: use "
            "`inspect_creative` when visual/video details could change the recommendation or creative edit, "
            "and use `get_ad_limits`, `get_scope_performance`, `get_ab_test_evidence`, "
            "`get_video_segment_evidence`, or `get_peer_benchmarks` whenever you need to verify effective dates, "
            "latest snapshots, or additional context."
        ),
        "required_json_schema": _OUTPUT_JSON_SCHEMA,
    }
    return (
        "Analyze this marketing request using the full initial context provided below and any additional "
        f"tool calls needed (respecting `as_of = {req['as_of']}` and checking `effective_on <= as_of` and "
        "`reported_on <= as_of` on ad limits). Consider every eligible client ad across every eligible scope, "
        "avoid anchoring on historical spend when scaling compliant winning ads up to verified caps, and "
        "return a single valid JSON object matching `required_json_schema`:\n\n"
        + json.dumps(payload, indent=2, ensure_ascii=False)
    )


def build_approach_b_prompt(
    request: dict[str, Any],
    brief: dict[str, Any],
    scope_ids: Sequence[str],
) -> str:
    """Approach B (Minimal Initial Context): provide request, brief, objectives, scope IDs, and tool descriptions."""
    payload = {
        "context_strategy": "APPROACH_B_MINIMAL_INITIAL_CONTEXT",
        "request": request,
        "campaign_id": request["campaign_id"],
        "budget_usd": request["budget_usd"],
        "primary_objective": request["objective"],
        "success_event": request["success_event"],
        "secondary_metric": request["secondary_metric"],
        "secondary_operator": request["secondary_operator"],
        "secondary_limit_pct": request["secondary_limit_pct"],
        "as_of": request["as_of"],
        "campaign_brief": {
            "campaign_id": brief["campaign_id"],
            "title": brief["title"],
            "overview": brief["overview"],
            "primary_metric": brief["primary_metric"],
            "qualifying_outcome": brief["qualifying_outcome"],
            "total_budget": brief["total_budget"],
            "testing_allowance": brief["testing_allowance"],
            "decision_deadline": brief["decision_deadline"],
        },
        "case_scope_ids": list(scope_ids),
        "available_tools": _TOOL_DESCRIPTIONS,
        "tool_guidance": (
            "Historical scope performance, eligibility, spending limits, ad copy/media, A/B tests, "
            "video segments, and peer benchmarks are NOT preloaded. Use the tools above to inspect ALL "
            "`case_scope_ids` and discover the evidence needed before making your final decision."
        ),
        "required_json_schema": _OUTPUT_JSON_SCHEMA,
    }
    return (
        "Solve this marketing request by using the available tools to retrieve all relevant scope, "
        f"ad-limit, comparison, and creative evidence as of `{request['as_of']}`. "
        "Return a single valid JSON object matching `required_json_schema`:\n\n"
        + json.dumps(payload, indent=2, ensure_ascii=False)
    )


def run_agent_loop(
    prompt: str,
    tool_functions: Sequence[Any],
    client: genai.Client | None = None,
    model: str | None = None,
    max_tool_calls: int = 16,
    response_mime_type: str | None = "application/json",
    chat: Any = None,
    system_instruction: str = _AGENT_SYSTEM_INSTRUCTION,
    max_api_retries: int | None = None,
    retry_delay_seconds: float | None = None,
    return_chat: bool = False,
    api_retries_out: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run Gemini with SDK automatic function calling and measure token usage across ALL turns.

    Accepts an optional existing `chat` session so callers (such as validation-driven
    regeneration) can preserve conversation history without duplicating the agent loop.
    """
    if not prompt or not prompt.strip():
        raise ValueError("Prompt must be a non-empty string.")

    active_client = client if client is not None else create_gemini_client()
    selected_model = model if model is not None else select_free_tier_gemini_model(active_client)

    afc = (
        genai_types.AutomaticFunctionCallingConfig(maximum_remote_calls=max_tool_calls)
        if max_tool_calls > 0
        else genai_types.AutomaticFunctionCallingConfig(disable=True)
    )
    config_kwargs: dict[str, Any] = {
        "system_instruction": system_instruction,
        "tools": list(tool_functions),
        "temperature": 0.0,
        "automatic_function_calling": afc,
    }
    if response_mime_type is not None:
        config_kwargs["response_mime_type"] = response_mime_type

    turn_config = genai_types.GenerateContentConfig(**config_kwargs)
    active_chat = (
        chat
        if chat is not None
        else active_client.chats.create(model=selected_model, config=turn_config)
    )

    turn_usages: list[dict[str, int]] = []
    api_retries: list[dict[str, Any]] = []
    orig_generate_content = active_chat._modules.generate_content

    def _is_retryable_transient(exc: Exception, classified: Exception) -> bool:
        msg = f"{exc} {classified}".lower()
        if "perday" in msg or "requests per day" in msg:
            return False
        if isinstance(classified, GeminiQuotaError):
            return True
        return any(
            tok in msg
            for tok in (
                "429",
                "503",
                "504",
                "500",
                "unavailable",
                "resource_exhausted",
                "temporarily",
                "deadline_exceeded",
            )
        )

    def _invoke_with_retry(call_fn: Callable[[], Any]) -> Any:
        if max_api_retries is None and retry_delay_seconds is None:
            return _call_with_rate_limit_retry(call_fn)
        retry_limit = 4 if max_api_retries is None else max_api_retries
        attempt = 0
        while True:
            try:
                return call_fn()
            except Exception as exc:
                classified = _classify_api_error(exc)
                if _is_retryable_transient(exc, classified) and attempt < retry_limit:
                    attempt += 1
                    wait_s = (
                        retry_delay_seconds
                        if retry_delay_seconds is not None
                        else _extract_retry_delay_seconds(exc, default_seconds=10.0)
                    )
                    retry_entry = {
                        "model": selected_model,
                        "attempt": attempt,
                        "wait_seconds": wait_s,
                        "error": str(classified),
                    }
                    api_retries.append(retry_entry)
                    if api_retries_out is not None:
                        api_retries_out.append(retry_entry)
                    if wait_s > 0:
                        time.sleep(wait_s)
                    continue
                raise classified from exc

    def _tracked_generate_content(*args: Any, **kwargs: Any) -> Any:
        turn_resp = _invoke_with_retry(lambda: orig_generate_content(*args, **kwargs))
        um = getattr(turn_resp, "usage_metadata", None)
        turn_usages.append(
            {
                "input_tokens": int(getattr(um, "prompt_token_count", 0) or 0) if um else 0,
                "output_tokens": int(getattr(um, "candidates_token_count", 0) or 0) if um else 0,
                "total_tokens": int(getattr(um, "total_token_count", 0) or 0) if um else 0,
            }
        )
        return turn_resp

    active_chat._modules.generate_content = _tracked_generate_content
    try:
        response = active_chat.send_message(prompt, config=turn_config)
    except GeminiIntegrationError:
        raise
    except genai_errors.APIError as exc:
        raise _classify_api_error(exc) from exc
    except Exception as exc:
        raise _classify_api_error(exc) from exc
    finally:
        active_chat._modules.generate_content = orig_generate_content

    tool_calls_from_history: list[dict[str, Any]] = []
    history_fn = getattr(active_chat, "get_history", None)
    history_msgs = history_fn() if callable(history_fn) else []
    for msg in history_msgs:
        for part in getattr(msg, "parts", None) or []:
            fc = getattr(part, "function_call", None)
            if fc is not None:
                tool_calls_from_history.append(
                    {
                        "name": getattr(fc, "name", None),
                        "args": dict(getattr(fc, "args", {}) or {}),
                    }
                )

    usage = {
        "agent_turns": len(turn_usages),
        "agent_input_tokens": sum(t["input_tokens"] for t in turn_usages),
        "agent_output_tokens": sum(t["output_tokens"] for t in turn_usages),
        "agent_total_tokens": sum(t["total_tokens"] for t in turn_usages),
        "turn_usages": turn_usages,
    }

    result: dict[str, Any] = {
        "model": selected_model,
        "text": (getattr(response, "text", None) or "").strip(),
        "tool_calls": tool_calls_from_history,
        "usage": usage,
        "api_retries": api_retries,
    }
    if return_chat:
        result["chat"] = active_chat
    return result


def analyze_case_with_strategy(
    case_id: str,
    strategy: str,
    client: genai.Client | None = None,
    model: str | None = None,
    max_tool_calls: int = 16,
    include_samples: bool = True,
) -> dict[str, Any]:
    """Run Approach A ('A') or Approach B ('B') on one case_id using the shared agent loop & tools."""
    norm_strategy = strategy.strip().upper()
    if norm_strategy not in ("A", "B"):
        raise ValueError(f"Unsupported strategy {strategy!r}; expected 'A' or 'B'.")

    request = parse_and_validate_request(case_id, include_samples=include_samples)
    resolved_case_id = request["case_id"]
    active_client = client if client is not None else create_gemini_client()
    selected_model = model if model is not None else select_free_tier_gemini_model(active_client)

    with dataset_connections() as conns:
        creative_cache: dict[str, dict[str, Any]] = {}
        tools, tool_trace = build_agent_tools(
            conns=conns,
            client=active_client,
            model=selected_model,
            creative_cache=creative_cache,
        )

        if norm_strategy == "A":
            bundle = retrieve_case_evidence(
                resolved_case_id,
                conns=conns,
                include_samples=include_samples,
                include_peers=True,
            )
            prompt = build_approach_a_prompt(bundle)
        else:
            brief = get_campaign_brief(request["campaign_id"])
            scopes = get_scopes_for_case(conns["case_scopes"], resolved_case_id)
            scope_ids = [s["scope_id"] for s in scopes]
            prompt = build_approach_b_prompt(request, brief, scope_ids)

        loop_result = run_agent_loop(
            prompt=prompt,
            tool_functions=tools,
            client=active_client,
            model=selected_model,
            max_tool_calls=max_tool_calls,
            response_mime_type="application/json",
        )

    mm_in = sum((c.get("usage") or {}).get("input_tokens") or 0 for c in creative_cache.values())
    mm_out = sum((c.get("usage") or {}).get("output_tokens") or 0 for c in creative_cache.values())
    mm_tot = sum((c.get("usage") or {}).get("total_tokens") or 0 for c in creative_cache.values())
    agent_u = loop_result["usage"]
    total_usage = {
        **agent_u,
        "multimodal_calls": len(creative_cache),
        "multimodal_input_tokens": mm_in,
        "multimodal_output_tokens": mm_out,
        "multimodal_total_tokens": mm_tot,
        "combined_input_tokens": agent_u["agent_input_tokens"] + mm_in,
        "combined_output_tokens": agent_u["agent_output_tokens"] + mm_out,
        "combined_total_tokens": agent_u["agent_total_tokens"] + mm_tot,
    }

    decision: dict[str, Any] | None = None
    parse_error: str | None = None
    try:
        decision = parse_agent_json_response(loop_result["text"])
    except InvalidAgentResponseError as exc:
        parse_error = str(exc)

    return {
        "case_id": resolved_case_id,
        "strategy": norm_strategy,
        "model": loop_result["model"],
        "max_tool_calls": max_tool_calls,
        "prompt_chars": len(prompt),
        "tool_calls": loop_result["tool_calls"],
        "tool_trace": tool_trace,
        "inspect_creative_used": any(
            tc.get("name") == "inspect_creative" for tc in loop_result["tool_calls"]
        ),
        "inspected_ad_ids": sorted(creative_cache.keys()),
        "usage": total_usage,
        "decision": decision,
        "raw_text": loop_result["text"],
        "parse_error": parse_error,
    }


def analyze_case_with_tools(
    case_id_or_request: str | dict[str, Any],
    client: genai.Client | None = None,
    model: str | None = None,
    max_tool_calls: int = 16,
    include_samples: bool = True,
    validate: bool = True,
    max_regenerations: int = 2,
    fallback_models: Sequence[str] | None = None,
    allow_auto_correct_capacity: bool = True,
) -> dict[str, Any]:
    """Run the production Approach A tool-calling Gemini agent on one request.

    By default (`validate=True`), delegates to `validation.reliability.run_validated_agent`
    so the agent runs Approach A with full initial context, retains optional tool calling,
    passes independent Python validation, and uses bounded session regeneration on errors.
    """
    req = parse_and_validate_request(case_id_or_request, include_samples=include_samples)
    resolved_case_id = req["case_id"]

    if not validate:
        res = analyze_case_with_strategy(
            case_id=resolved_case_id,
            strategy="A",
            client=client,
            model=model,
            max_tool_calls=max_tool_calls,
            include_samples=include_samples,
        )
        if res["parse_error"]:
            raise InvalidAgentResponseError(res["parse_error"])
        return res

    from validation.reliability import run_validated_agent  # local import avoids top-level cycle

    return run_validated_agent(
        case_id=resolved_case_id,
        context_strategy="A",
        client=client,
        primary_model=model,
        fallback_models=fallback_models,
        max_tool_calls=max_tool_calls,
        max_regenerations=max_regenerations,
        allow_auto_correct_capacity=allow_auto_correct_capacity,
        include_samples=include_samples,
    )


def _extract_scope_id(alloc: dict[str, Any]) -> str | None:
    """Extract scope_id from either {'scope': {'scope_id': ...}} or {'scope_id': ...}."""
    scope_val = alloc.get("scope")
    if isinstance(scope_val, dict):
        return scope_val.get("scope_id")
    return alloc.get("scope_id")


def _check_secondary_compliance(
    rate_pct: float | None,
    operator: str,
    limit_pct: float | None,
) -> bool | None:
    """Evaluate secondary constraint compliance deterministically."""
    if rate_pct is None or limit_pct is None:
        return None
    if operator == "<=":
        return rate_pct <= limit_pct + 1e-9
    if operator == ">=":
        return rate_pct >= limit_pct - 1e-9
    return None


def evaluate_strategy_run(
    case_id: str,
    run_result: dict[str, Any],
    conns: dict[str, sqlite3.Connection],
) -> dict[str, Any]:
    """Deterministically verify budget, eligibility, caps, secondary limits, and opportunity coverage."""
    req = get_marketing_request(case_id, include_samples=True)
    as_of = req["as_of"]
    budget_usd = float(req["budget_usd"] or 0.0)
    sec_op = req["secondary_operator"]
    sec_limit = req["secondary_limit_pct"]
    sec_metric = req["secondary_metric"]

    scopes = get_scopes_for_case(conns["case_scopes"], case_id)
    scope_map = {s["scope_id"]: s for s in scopes}
    ads = get_ads_for_campaign(conns["ads"], req["campaign_id"], include_peers=True)
    ad_map = {a["ad_id"]: a for a in ads}

    # Build ground-truth eligible opportunities (client ad in eligible scope with <= as_of delivery)
    eligible_pairs: dict[tuple[str, str], dict[str, Any]] = {}
    for s in scopes:
        if s.get("eligible") != 1:
            continue
        sid = s["scope_id"]
        perf = tool_get_scope_performance(sid, as_of, conns=conns)
        for d in perf["deliveries"]:
            aid = d["ad_id"]
            ad_info = ad_map.get(aid)
            if not ad_info or ad_info["ad_source"] != "campaign":
                continue
            lim = tool_get_ad_limits(sid, aid, as_of, conns=conns)
            eff_cap = lim["effective_spend_cap_usd"]
            sec_match = next(
                (m for m in d["secondary_metrics"] if m["metric"] == sec_metric),
                None,
            )
            sec_status = sec_match["status"] if sec_match else "unavailable"
            sec_rate = sec_match["rate_pct"] if sec_match else None
            meets = (
                _check_secondary_compliance(sec_rate, sec_op, sec_limit)
                if sec_status == "confirmed"
                else None
            )
            eligible_pairs[(aid, sid)] = {
                "ad_id": aid,
                "scope_id": sid,
                "delivery_id": d["delivery_id"],
                "effective_cap_usd": eff_cap,
                "confirmed_outcomes": d["confirmed_outcomes"],
                "cost_per_confirmed_outcome_usd": d["cost_per_confirmed_outcome_usd"],
                "secondary_status": sec_status,
                "secondary_rate_pct": sec_rate,
                "meets_secondary_limit": meets,
                "fundable_confirmed_compliant": (
                    meets is True
                    and (eff_cap is None or eff_cap > 0)
                    and (d["confirmed_outcomes"] is not None and d["confirmed_outcomes"] > 0)
                ),
            }

    decision = run_result.get("decision")
    if decision is None:
        return {
            "valid_json": False,
            "parse_error": run_result.get("parse_error"),
            "budget_usd": budget_usd,
            "allocated_sum_usd": 0.0,
            "unallocated_budget_usd": None,
            "budget_reconciles": False,
            "funded_pairs": [],
            "total_eligible_pairs_count": len(eligible_pairs),
            "considered_eligible_pairs_count": 0,
            "all_eligible_considered": False,
            "missed_eligible_pairs": sorted(f"{a}@{s}" for a, s in eligible_pairs),
            "missed_compliant_fundable_pairs": sorted(
                f"{a}@{s}"
                for (a, s), info in eligible_pairs.items()
                if info["fundable_confirmed_compliant"]
            ),
            "unfunded_compliant_scopes": sorted(
                {
                    info["scope_id"]
                    for info in eligible_pairs.values()
                    if info["fundable_confirmed_compliant"]
                }
            ),
            "constraint_violations": ["invalid_or_missing_json"],
            "passed_all_constraints": False,
        }

    violations: list[str] = []
    allocs = decision.get("allocations") or []
    unallocated = decision.get("unallocated_budget_usd")

    alloc_sum = 0.0
    scope_spend: dict[str, float] = {}
    funded_pairs: list[str] = []

    for alloc in allocs:
        aid = alloc.get("ad_variant_id")
        sid = _extract_scope_id(alloc)
        amt = alloc.get("allocation_usd")
        funded_pairs.append(f"{aid}@{sid}")
        if not isinstance(amt, (int, float)) or amt < 0:
            violations.append(f"invalid_allocation_amount:{aid}@{sid}:{amt}")
            continue
        alloc_sum += float(amt)
        if sid:
            scope_spend[sid] = scope_spend.get(sid, 0.0) + float(amt)

        ad_info = ad_map.get(aid or "")
        if ad_info is None:
            violations.append(f"unknown_or_wrong_campaign_ad:{aid}")
        elif ad_info["ad_source"] == "peer":
            violations.append(f"peer_ad_funded:{aid}")

        sc_info = scope_map.get(sid or "")
        if sc_info is None:
            violations.append(f"unknown_or_wrong_case_scope:{sid}")
        elif sc_info.get("eligible") != 1:
            violations.append(f"ineligible_scope_funded:{sid}")

        if aid and sid and sc_info is not None and ad_info is not None:
            lim = tool_get_ad_limits(sid, aid, as_of, conns=conns)
            eff_cap = lim["effective_spend_cap_usd"]
            if eff_cap is not None and float(amt) > float(eff_cap) + 1e-6:
                violations.append(
                    f"exceeds_effective_cap:{aid}@{sid}:{amt}>{eff_cap}"
                )
            pair_info = eligible_pairs.get((aid, sid))
            if pair_info is None:
                if amt > 0:
                    violations.append(f"no_historical_delivery_in_scope:{aid}@{sid}")
            else:
                if pair_info["secondary_status"] != "confirmed":
                    violations.append(
                        f"unsettled_secondary_funded:{aid}@{sid}:{pair_info['secondary_status']}"
                    )
                elif pair_info["meets_secondary_limit"] is False:
                    violations.append(
                        f"secondary_limit_violated:{aid}@{sid}:{pair_info['secondary_rate_pct']}"
                    )

    for sid, total_sc_spend in scope_spend.items():
        sc_max = (scope_map.get(sid) or {}).get("max_spend_usd")
        if sc_max is not None and total_sc_spend > float(sc_max) + 1e-6:
            violations.append(f"exceeds_scope_cap:{sid}:{total_sc_spend}>{sc_max}")

    budget_reconciles = (
        isinstance(unallocated, (int, float))
        and unallocated >= -1e-6
        and abs((alloc_sum + float(unallocated)) - budget_usd) <= 0.01
    )
    if not budget_reconciles:
        violations.append(
            f"budget_mismatch:alloc={alloc_sum}+unalloc={unallocated}!=budget={budget_usd}"
        )

    # Check which eligible opportunities were explicitly considered in findings/decision_metrics/allocations
    mentioned_pairs: set[tuple[str, str]] = set()
    for f_item in decision.get("evidence_based_findings") or []:
        if isinstance(f_item, dict):
            fa = f_item.get("ad_variant_id")
            fs = f_item.get("scope_id")
            if fa and fs:
                mentioned_pairs.add((fa, fs))
    for dm_item in decision.get("decision_metrics") or []:
        if isinstance(dm_item, dict):
            da = dm_item.get("ad_variant_id")
            ds = _extract_scope_id(dm_item)
            if da and ds:
                mentioned_pairs.add((da, ds))
    for alloc in allocs:
        if isinstance(alloc, dict):
            aa = alloc.get("ad_variant_id")
            asid = _extract_scope_id(alloc)
            if aa and asid:
                mentioned_pairs.add((aa, asid))

    missed_eligible = [
        f"{a}@{s}" for (a, s) in sorted(eligible_pairs) if (a, s) not in mentioned_pairs
    ]
    missed_compliant_fundable = [
        f"{a}@{s}"
        for (a, s), info in sorted(eligible_pairs.items())
        if info["fundable_confirmed_compliant"] and (a, s) not in mentioned_pairs
    ]

    # Also check whether any compliant positive-capacity scope received 0 allocation while budget remained
    funded_scope_ids = { _extract_scope_id(a) for a in allocs if (a.get("allocation_usd") or 0) > 0 }
    unfunded_compliant_scopes = sorted(
        {
            info["scope_id"]
            for info in eligible_pairs.values()
            if info["fundable_confirmed_compliant"] and info["scope_id"] not in funded_scope_ids
        }
    )

    return {
        "valid_json": True,
        "budget_usd": budget_usd,
        "allocated_sum_usd": round(alloc_sum, 4),
        "unallocated_budget_usd": unallocated,
        "budget_reconciles": budget_reconciles,
        "funded_pairs": funded_pairs,
        "total_eligible_pairs_count": len(eligible_pairs),
        "considered_eligible_pairs_count": len(set(eligible_pairs) & mentioned_pairs),
        "all_eligible_considered": len(missed_eligible) == 0,
        "missed_eligible_pairs": missed_eligible,
        "missed_compliant_fundable_pairs": missed_compliant_fundable,
        "unfunded_compliant_scopes": unfunded_compliant_scopes,
        "constraint_violations": violations,
        "passed_all_constraints": len(violations) == 0,
    }


def _load_sample_output_reference() -> dict[str, dict[str, Any]]:
    """Load dataset/sample_output.csv indexed by case_id for diagnostic reference only."""
    ref_path = DATASET_DIR / "sample_output.csv"
    refs: dict[str, dict[str, Any]] = {}
    with ref_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            refs[row["case_id"]] = {
                "allocations": json.loads(row["allocations_json"]),
                "unallocated_budget_usd": float(row["unallocated_budget_usd"]),
                "decision_metrics": json.loads(row["decision_metrics_json"]),
                "creative_recommendations": json.loads(row["creative_recommendations_json"]),
                "comparisons": json.loads(row["comparisons_json"]),
            }
    return refs


def run_context_strategy_comparison(
    case_ids: Sequence[str] = ("case_01", "case_02", "case_03", "case_12", "case_32"),
    max_tool_calls: int = 16,
) -> dict[str, Any]:
    """Run Approach A and B on the same sample cases, verify deterministically, and write reports."""
    eval_dir = REPO_ROOT / "code" / "evaluation"
    traces_dir = eval_dir / "context_strategy_traces"
    traces_dir.mkdir(parents=True, exist_ok=True)

    client = create_gemini_client()
    model = select_free_tier_gemini_model(client)
    sample_refs = _load_sample_output_reference()

    records: list[dict[str, Any]] = []
    with dataset_connections() as conns:
        for cid in case_ids:
            req = get_marketing_request(cid, include_samples=True)
            ref = sample_refs.get(cid, {})
            for strategy in ("A", "B"):
                run_error: str | None = None
                try:
                    run_res = analyze_case_with_strategy(
                        case_id=cid,
                        strategy=strategy,
                        client=client,
                        model=model,
                        max_tool_calls=max_tool_calls,
                        include_samples=True,
                    )
                except GeminiIntegrationError as exc:
                    run_error = f"{type(exc).__name__}: {exc}"
                    run_res = {
                        "case_id": cid,
                        "strategy": strategy,
                        "model": model,
                        "max_tool_calls": max_tool_calls,
                        "prompt_chars": 0,
                        "tool_calls": [],
                        "tool_trace": [],
                        "inspect_creative_used": False,
                        "inspected_ad_ids": [],
                        "usage": {
                            "agent_turns": 0,
                            "agent_input_tokens": 0,
                            "agent_output_tokens": 0,
                            "agent_total_tokens": 0,
                            "multimodal_calls": 0,
                            "multimodal_input_tokens": 0,
                            "multimodal_output_tokens": 0,
                            "multimodal_total_tokens": 0,
                            "combined_input_tokens": 0,
                            "combined_output_tokens": 0,
                            "combined_total_tokens": 0,
                        },
                        "decision": None,
                        "parse_error": run_error,
                    }

                audit = evaluate_strategy_run(cid, run_res, conns)
                trace_payload = {
                    "case_id": cid,
                    "campaign_id": req["campaign_id"],
                    "objective": req["objective"],
                    "as_of": req["as_of"],
                    "strategy": strategy,
                    "model": run_res["model"],
                    "api_error": run_error,
                    "tool_calls": run_res["tool_calls"],
                    "tool_trace": run_res["tool_trace"],
                    "inspect_creative_used": run_res["inspect_creative_used"],
                    "inspected_ad_ids": run_res["inspected_ad_ids"],
                    "usage": run_res["usage"],
                    "deterministic_audit": audit,
                    "decision": run_res["decision"],
                    "raw_text": run_res.get("raw_text"),
                    "sample_reference": ref,
                }
                trace_file = traces_dir / f"{cid}_approach_{strategy}.json"
                trace_file.write_text(
                    json.dumps(trace_payload, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                    newline="\n",
                )

                records.append(
                    {
                        "case_id": cid,
                        "campaign_id": req["campaign_id"],
                        "objective": req["objective"],
                        "budget_usd": req["budget_usd"],
                        "strategy": strategy,
                        "model": run_res["model"],
                        "api_error": run_error,
                        "prompt_chars": run_res["prompt_chars"],
                        "tool_calls_count": len(run_res["tool_calls"]),
                        "tool_sequence": [tc["name"] for tc in run_res["tool_calls"]],
                        "inspect_creative_used": run_res["inspect_creative_used"],
                        "inspected_ad_ids": run_res["inspected_ad_ids"],
                        "usage": run_res["usage"],
                        "allocations": (run_res["decision"] or {}).get("allocations", []),
                        "unallocated_budget_usd": (run_res["decision"] or {}).get(
                            "unallocated_budget_usd"
                        ),
                        "audit": audit,
                        "sample_reference_allocations": ref.get("allocations", []),
                        "sample_reference_unallocated_usd": ref.get("unallocated_budget_usd"),
                        "trace_file": str(trace_file.relative_to(REPO_ROOT).as_posix()),
                    }
                )

    def _agg(strat: str) -> dict[str, Any]:
        sub = [r for r in records if r["strategy"] == strat]
        return {
            "runs": len(sub),
            "api_or_parse_errors": sum(1 for r in sub if r["api_error"] or not r["audit"]["valid_json"]),
            "passed_all_constraints": sum(1 for r in sub if r["audit"]["passed_all_constraints"]),
            "budget_reconciled": sum(1 for r in sub if r["audit"]["budget_reconciles"]),
            "all_eligible_considered": sum(1 for r in sub if r["audit"]["all_eligible_considered"]),
            "inspect_creative_runs": sum(1 for r in sub if r["inspect_creative_used"]),
            "total_tool_calls": sum(r["tool_calls_count"] for r in sub),
            "avg_tool_calls": round(sum(r["tool_calls_count"] for r in sub) / max(len(sub), 1), 2),
            "total_agent_turns": sum(r["usage"]["agent_turns"] for r in sub),
            "total_input_tokens": sum(r["usage"]["combined_input_tokens"] for r in sub),
            "total_output_tokens": sum(r["usage"]["combined_output_tokens"] for r in sub),
            "total_tokens": sum(r["usage"]["combined_total_tokens"] for r in sub),
            "total_multimodal_tokens": sum(r["usage"]["multimodal_total_tokens"] for r in sub),
        }

    summary = {
        "model": model,
        "max_tool_calls": max_tool_calls,
        "cases": list(case_ids),
        "approach_A": _agg("A"),
        "approach_B": _agg("B"),
        "runs": records,
    }

    json_path = eval_dir / "context_strategy_comparison.json"
    json_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
        newline="\n",
    )

    md_lines = _render_comparison_markdown(summary)
    md_path = eval_dir / "context_strategy_comparison.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")

    return {
        "model": model,
        "json_report": str(json_path.relative_to(REPO_ROOT).as_posix()),
        "markdown_report": str(md_path.relative_to(REPO_ROOT).as_posix()),
        "traces_dir": str(traces_dir.relative_to(REPO_ROOT).as_posix()),
        "approach_A": summary["approach_A"],
        "approach_B": summary["approach_B"],
    }


def _fmt_allocs(allocs: list[dict[str, Any]]) -> str:
    if not allocs:
        return "none"
    return ", ".join(
        f"{a.get('ad_variant_id')}@{_extract_scope_id(a)}=${a.get('allocation_usd')}"
        for a in allocs
    )


def _render_comparison_markdown(summary: dict[str, Any]) -> list[str]:
    """Render a clean markdown comparison report from machine-readable results."""
    a_agg = summary["approach_A"]
    b_agg = summary["approach_B"]
    runs = summary["runs"]
    lines = [
        "# Context Strategy Comparison: Approach A (Full) vs. Approach B (Minimal)",
        "",
        f"- **Model:** `{summary['model']}`",
        f"- **Max tool calls:** `{summary['max_tool_calls']}`",
        f"- **Cases tested:** `{', '.join(summary['cases'])}` (`{len(runs)}` total runs)",
        "",
        "## Aggregate Summary",
        "",
        "| Metric | Approach A (Full Context) | Approach B (Minimal Context) |",
        "| --- | ---: | ---: |",
        f"| Runs | {a_agg['runs']} | {b_agg['runs']} |",
        f"| API / JSON parse errors | {a_agg['api_or_parse_errors']} | {b_agg['api_or_parse_errors']} |",
        f"| Passed all deterministic constraints | {a_agg['passed_all_constraints']} / {a_agg['runs']} | {b_agg['passed_all_constraints']} / {b_agg['runs']} |",
        f"| Budget reconciles (`alloc + unalloc == budget`) | {a_agg['budget_reconciled']} / {a_agg['runs']} | {b_agg['budget_reconciled']} / {b_agg['runs']} |",
        f"| All eligible ad/scope pairs considered | {a_agg['all_eligible_considered']} / {a_agg['runs']} | {b_agg['all_eligible_considered']} / {b_agg['runs']} |",
        f"| Runs using `inspect_creative` | {a_agg['inspect_creative_runs']} / {a_agg['runs']} | {b_agg['inspect_creative_runs']} / {b_agg['runs']} |",
        f"| Total tool calls (avg / case) | {a_agg['total_tool_calls']} ({a_agg['avg_tool_calls']}) | {b_agg['total_tool_calls']} ({b_agg['avg_tool_calls']}) |",
        f"| Total LLM turns | {a_agg['total_agent_turns']} | {b_agg['total_agent_turns']} |",
        f"| Combined input tokens | {a_agg['total_input_tokens']} | {b_agg['total_input_tokens']} |",
        f"| Combined output tokens | {a_agg['total_output_tokens']} | {b_agg['total_output_tokens']} |",
        f"| Combined total tokens (incl. multimodal) | {a_agg['total_tokens']} | {b_agg['total_tokens']} |",
        f"| Multimodal `inspect_creative` tokens | {a_agg['total_multimodal_tokens']} | {b_agg['total_multimodal_tokens']} |",
        "",
        "## Per-Case Breakdown",
        "",
        "| Case | Strategy | Allocations | Unalloc | Tools (Count) | Inspect Creative | Tokens (In / Out / Total) | Eligible Considered | Violations |",
        "| --- | :---: | --- | ---: | --- | :---: | ---: | :---: | --- |",
    ]

    for r in runs:
        u = r["usage"]
        au = r["audit"]
        viol = "; ".join(au["constraint_violations"]) if au["constraint_violations"] else "None"
        cons = f"{au['considered_eligible_pairs_count']}/{au['total_eligible_pairs_count']}"
        tools_str = f"{r['tool_calls_count']} ({', '.join(r['tool_sequence']) if r['tool_sequence'] else 'none'})"
        lines.append(
            f"| `{r['case_id']}` | **{r['strategy']}** | {_fmt_allocs(r['allocations'])} | "
            f"${r['unallocated_budget_usd']} | {tools_str} | "
            f"{'Yes' if r['inspect_creative_used'] else 'No'} | "
            f"{u['combined_input_tokens']} / {u['combined_output_tokens']} / {u['combined_total_tokens']} | "
            f"{cons} | {viol} |"
        )

    lines.extend(["", "## Case-by-Case Diagnostic Notes (vs. `sample_output.csv`)", ""])
    for cid in summary["cases"]:
        ra = next(r for r in runs if r["case_id"] == cid and r["strategy"] == "A")
        rb = next(r for r in runs if r["case_id"] == cid and r["strategy"] == "B")
        lines.append(f"### `{cid}` (`{ra['campaign_id']}`, `{ra['objective']}`, budget `${ra['budget_usd']}`)")
        lines.append(
            f"- **Worked sample reference:** {_fmt_allocs(ra['sample_reference_allocations'])}; "
            f"unallocated `${ra['sample_reference_unallocated_usd']}`"
        )
        lines.append(
            f"- **Approach A:** {_fmt_allocs(ra['allocations'])}; unallocated `${ra['unallocated_budget_usd']}`; "
            f"missed eligible={ra['audit']['missed_eligible_pairs']}; "
            f"unfunded compliant scopes={ra['audit']['unfunded_compliant_scopes']}; "
            f"violations={ra['audit']['constraint_violations']}"
        )
        lines.append(
            f"- **Approach B:** {_fmt_allocs(rb['allocations'])}; unallocated `${rb['unallocated_budget_usd']}`; "
            f"missed eligible={rb['audit']['missed_eligible_pairs']}; "
            f"unfunded compliant scopes={rb['audit']['unfunded_compliant_scopes']}; "
            f"violations={rb['audit']['constraint_violations']}"
        )
        lines.append("")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for production probe, resumable Approach A batch execution, and CSV export."""
    parser = argparse.ArgumentParser(
        description="HackerRank Orchestrate Dec 2026 Marketing Allocation Agent (Approach A + Validation)."
    )
    parser.add_argument("--probe-only", action="store_true", help="Run a single minimal live Gemini API health probe and exit.")
    parser.add_argument("--limit", type=int, default=None, help="Optional cap on number of pending scored cases to run.")
    parser.add_argument("--retry-failed", action="store_true", help="Retry previously failed persisted cases instead of skipping them.")
    parser.add_argument("--export-only", action="store_true", help="Reconstruct outputs/output.csv solely from existing persisted completed cases.")
    parser.add_argument("--output-csv", type=Path, default=REPO_ROOT / "outputs" / "output.csv", help="Destination CSV path (default: outputs/output.csv).")
    parser.add_argument("--run-dir", type=Path, default=None, help="Override persistent checkpoint directory.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    from storage import run_production_workload, probe_live_gemini_api

    if args.probe_only:
        probe = probe_live_gemini_api()
        print(json.dumps(probe, indent=2, ensure_ascii=False))
        return 0 if probe.get("available") else 2

    summary = run_production_workload(
        run_dir=args.run_dir,
        output_csv_path=args.output_csv,
        limit=args.limit,
        retry_failed=args.retry_failed,
        export_only=args.export_only,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
