"""Output CSV formatter and independent whole-file CSV validator."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sqlite3
from typing import Any, Sequence

from .ground_truth import CaseVerificationContext, build_case_verification_context
from .validators import (
    BUDGET_TOLERANCE_USD,
    ValidationReport,
    _is_real_number,
    validate_and_correct_capacity,
    validate_budget,
    validate_eligibility,
    validate_evidence,
    validate_objective_and_secondary,
    validate_schema,
)

OUTPUT_CSV_COLUMNS = [
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
]


def format_output_csv_row(decision: dict[str, Any]) -> dict[str, Any]:
    """Convert a validated agent decision into an `output.csv` row dict."""
    unalloc = float(decision["unallocated_budget_usd"])
    unalloc_out: int | float = int(unalloc) if abs(unalloc - round(unalloc)) < 1e-9 else round(unalloc, 2)
    return {
        "case_id": decision["case_id"],
        "allocations_json": json.dumps(decision.get("allocations", []), ensure_ascii=False),
        "unallocated_budget_usd": unalloc_out,
        "decision_metrics_json": json.dumps(decision.get("decision_metrics", []), ensure_ascii=False),
        "creative_recommendations_json": json.dumps(
            decision.get("creative_recommendations", []), ensure_ascii=False
        ),
        "comparisons_json": json.dumps(decision.get("comparisons", []), ensure_ascii=False),
        "evidence_refs_json": json.dumps(decision.get("evidence_refs", []), ensure_ascii=False),
        "rationale": decision.get("rationale", ""),
    }


def write_validated_output_csv(
    decisions: Sequence[dict[str, Any]],
    output_path: Path,
    expected_case_ids: Sequence[str],
    conns: dict[str, sqlite3.Connection] | None = None,
    include_samples: bool = False,
) -> dict[str, Any]:
    """Write `output.csv` and immediately validate the written file independently."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_CSV_COLUMNS)
        writer.writeheader()
        for dec in decisions:
            writer.writerow(format_output_csv_row(dec))

    return validate_output_csv(
        csv_path=output_path,
        expected_case_ids=expected_case_ids,
        conns=conns,
        include_samples=include_samples,
    )


def validate_output_csv(
    csv_path: Path,
    expected_case_ids: Sequence[str],
    conns: dict[str, sqlite3.Connection] | None = None,
    include_samples: bool = True,
) -> dict[str, Any]:
    """Independently validate header, row coverage, JSON schemas, budget, constraints, and evidence."""
    if not csv_path.exists():
        return {
            "valid": False,
            "file_exists": False,
            "header_errors": [f"CSV file not found: {csv_path}"],
            "coverage_errors": [],
            "row_errors": {},
            "validated_rows": 0,
        }

    header_errors: list[str] = []
    coverage_errors: list[str] = []
    row_errors: dict[str, list[str]] = {}

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        raw_rows = list(reader)

    if not raw_rows:
        return {
            "valid": False,
            "file_exists": True,
            "header_errors": ["CSV file is completely empty (missing header)."],
            "coverage_errors": [],
            "row_errors": {},
            "validated_rows": 0,
        }

    header = raw_rows[0]
    if header != OUTPUT_CSV_COLUMNS:
        header_errors.append(
            f"Header mismatch: got {header}, expected exact order {OUTPUT_CSV_COLUMNS}."
        )

    expected_set = set(expected_case_ids)
    seen_ids: list[str] = []
    duplicate_ids: set[str] = set()
    parsed_rows: list[dict[str, str]] = []

    for r_idx, raw in enumerate(raw_rows[1:], start=2):
        row_key = f"row_{r_idx}"
        if len(raw) != len(OUTPUT_CSV_COLUMNS):
            row_errors.setdefault(row_key, []).append(
                f"Malformed row column count: got {len(raw)}, expected {len(OUTPUT_CSV_COLUMNS)}."
            )
            continue
        row_dict = dict(zip(OUTPUT_CSV_COLUMNS, raw))
        cid = (row_dict.get("case_id") or "").strip()
        if not cid:
            row_errors.setdefault(row_key, []).append("Missing empty `case_id`.")
            continue
        if cid in seen_ids:
            duplicate_ids.add(cid)
            row_errors.setdefault(cid, []).append(f"Duplicate `case_id` at CSV line {r_idx}.")
        seen_ids.append(cid)
        parsed_rows.append(row_dict)

    seen_set = set(seen_ids)
    missing_ids = sorted(expected_set - seen_set)
    unexpected_ids = sorted(seen_set - expected_set)
    if missing_ids:
        coverage_errors.append(f"Missing expected case_ids ({len(missing_ids)}): {missing_ids[:10]}")
    if unexpected_ids:
        coverage_errors.append(f"Unexpected case_ids ({len(unexpected_ids)}): {unexpected_ids[:10]}")
    if duplicate_ids:
        coverage_errors.append(f"Duplicate case_ids ({len(duplicate_ids)}): {sorted(duplicate_ids)[:10]}")

    json_cols = [
        ("allocations_json", "allocations"),
        ("decision_metrics_json", "decision_metrics"),
        ("creative_recommendations_json", "creative_recommendations"),
        ("comparisons_json", "comparisons"),
        ("evidence_refs_json", "evidence_refs"),
    ]

    for row in parsed_rows:
        cid = row["case_id"].strip()
        errs = row_errors.setdefault(cid, [])

        # Parse unallocated_budget_usd
        raw_unalloc = (row.get("unallocated_budget_usd") or "").strip()
        try:
            unalloc_val = float(raw_unalloc)
            if unalloc_val < -BUDGET_TOLERANCE_USD:
                errs.append(f"Negative `unallocated_budget_usd`: {unalloc_val}")
        except ValueError:
            errs.append(f"Invalid numeric `unallocated_budget_usd`: {raw_unalloc!r}")
            unalloc_val = None

        if not (row.get("rationale") or "").strip():
            errs.append("Empty `rationale` text.")

        reconstructed: dict[str, Any] = {
            "case_id": cid,
            "unallocated_budget_usd": unalloc_val,
            "rationale": row.get("rationale", ""),
            "evidence_based_findings": [],
        }

        json_parse_ok = True
        for csv_col, dec_key in json_cols:
            cell = (row.get(csv_col) or "").strip()
            try:
                val = json.loads(cell)
            except json.JSONDecodeError as exc:
                errs.append(f"Invalid JSON in `{csv_col}`: {exc}")
                json_parse_ok = False
                continue
            if not isinstance(val, list):
                errs.append(f"`{csv_col}` must be a JSON array, got {type(val).__name__}.")
                json_parse_ok = False
                continue
            reconstructed[dec_key] = val

        if not json_parse_ok or unalloc_val is None or cid not in expected_set:
            if not errs:
                row_errors.pop(cid, None)
            continue

        # Build DB context and verify full constraints, budget reconciliation, and evidence
        try:
            ctx: CaseVerificationContext = build_case_verification_context(
                cid, conns=conns, include_samples=include_samples
            )
        except Exception as exc:
            errs.append(f"Failed to load case verification context for `{cid}`: {exc}")
            continue

        reconstructed["objective_interpretation"] = {
            "primary_objective": ctx.objective,
            "success_event": ctx.success_event,
            "secondary_constraint": f"{ctx.secondary_metric} {ctx.secondary_operator} {ctx.secondary_limit_pct}%",
            "budget_usd": ctx.budget_usd,
            "as_of": ctx.as_of,
            "key_rules": [],
        }

        errs.extend(validate_schema(reconstructed, expected_case_id=cid))
        errs.extend(validate_budget(reconstructed, ctx.budget_usd, tolerance=BUDGET_TOLERANCE_USD))
        errs.extend(validate_eligibility(reconstructed, ctx))
        _, cap_errs, _, _ = validate_and_correct_capacity(reconstructed, ctx, allow_auto_correct=False)
        errs.extend(cap_errs)
        sec_errs, obj_errs = validate_objective_and_secondary(reconstructed, ctx)
        errs.extend(sec_errs)
        errs.extend(obj_errs)
        ev_errs, sem_errs, _ = validate_evidence(reconstructed, ctx)
        errs.extend(ev_errs)
        errs.extend(sem_errs)

        if not errs:
            row_errors.pop(cid, None)

    is_valid = not header_errors and not coverage_errors and not row_errors
    return {
        "valid": is_valid,
        "file_exists": True,
        "csv_path": str(csv_path),
        "header_errors": header_errors,
        "coverage_errors": coverage_errors,
        "row_errors": row_errors,
        "validated_rows": len(parsed_rows),
        "failed_rows_count": len(row_errors),
    }
