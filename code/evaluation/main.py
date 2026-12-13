"""Official evaluator for scored (500) and sample (37) campaign allocation runs."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
from typing import Any, Sequence

CODE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = CODE_DIR.parent
EVAL_DIR = CODE_DIR / "evaluation"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import main as agent_main  # noqa: E402
from storage import CaseExecutionStore, DEFAULT_PRODUCTION_RUN_DIR, utc_now_iso  # noqa: E402
from validation.csv_validator import OUTPUT_CSV_COLUMNS, validate_output_csv  # noqa: E402
from validation.ground_truth import build_case_verification_context  # noqa: E402
from validation.validators import (  # noqa: E402
    normalize_decision_payload,
    validate_and_correct_capacity,
    validate_budget,
    validate_eligibility,
    validate_evidence,
    validate_objective_and_secondary,
    validate_schema,
)


def _alloc_map(decision: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for item in decision.get("allocations") or []:
        if not isinstance(item, dict):
            continue
        aid = item.get("ad_variant_id")
        sid = (item.get("scope") or {}).get("scope_id") if isinstance(item.get("scope"), dict) else item.get("scope_id")
        if aid and sid:
            key = f"{aid}@{sid}"
            out[key] = round(out.get(key, 0.0) + float(item.get("allocation_usd") or 0.0), 6)
    return {k: v for k, v in out.items() if v > 0}


def evaluate_single_decision(
    case_id: str,
    decision: dict[str, Any] | None,
    req: dict[str, Any],
    ctx: Any,
    gold_decision: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one case separately across Schema, Constraints, Evidence, Objective, and optional GT agreement."""
    if decision is None:
        return {
            "case_id": case_id,
            "campaign_id": req["campaign_id"],
            "objective": req["objective"],
            "has_decision": False,
            "schema_valid": False,
            "constraints_valid": False,
            "evidence_valid": False,
            "objective_valid": False,
            "overall_pass": False,
            "exact_gt_agreement": None,
            "allocation_l1_usd": None,
            "verdict": "MISSING_DECISION",
            "errors": {
                "schema": ["No decision payload produced."],
                "constraints": [],
                "evidence": [],
                "objective": [],
            },
            "warnings": [],
        }

    normalized, norm_notes = normalize_decision_payload(decision)
    schema_errors = validate_schema(normalized, expected_case_id=case_id)
    if schema_errors:
        return {
            "case_id": case_id,
            "campaign_id": req["campaign_id"],
            "objective": req["objective"],
            "has_decision": True,
            "schema_valid": False,
            "constraints_valid": False,
            "evidence_valid": False,
            "objective_valid": False,
            "overall_pass": False,
            "exact_gt_agreement": False if gold_decision is not None else None,
            "allocation_l1_usd": None,
            "verdict": "FAIL_SCHEMA",
            "errors": {
                "schema": schema_errors,
                "constraints": [],
                "evidence": [],
                "objective": [],
            },
            "warnings": norm_notes,
        }

    budget_errs = validate_budget(normalized, ctx.budget_usd)
    elig_errs = validate_eligibility(normalized, ctx)
    _, cap_errs, _, _ = validate_and_correct_capacity(normalized, ctx, allow_auto_correct=False)
    sec_errs, obj_errs = validate_objective_and_secondary(normalized, ctx)
    ev_errs, sem_errs, ev_warnings = validate_evidence(normalized, ctx)

    constraint_errs = [*budget_errs, *elig_errs, *cap_errs, *sec_errs]
    evidence_all_errs = [*ev_errs, *sem_errs]

    schema_valid = True
    constraints_valid = len(constraint_errs) == 0
    evidence_valid = len(evidence_all_errs) == 0
    objective_valid = len(obj_errs) == 0
    overall_pass = all((schema_valid, constraints_valid, evidence_valid, objective_valid))

    exact_gt: bool | None = None
    l1_err: float | None = None
    if gold_decision is not None:
        pred_map = _alloc_map(normalized)
        gold_map = _alloc_map(gold_decision)
        keys = set(pred_map) | set(gold_map)
        l1_err = round(sum(abs(pred_map.get(k, 0.0) - gold_map.get(k, 0.0)) for k in keys), 4)
        pred_unalloc = float(normalized.get("unallocated_budget_usd") or 0.0)
        gold_unalloc = float(gold_decision.get("unallocated_budget_usd") or 0.0)
        exact_gt = l1_err <= 1e-6 and abs(pred_unalloc - gold_unalloc) <= 1e-6

    verdict = "PASS" if overall_pass else "FAIL"
    return {
        "case_id": case_id,
        "campaign_id": req["campaign_id"],
        "objective": req["objective"],
        "budget_usd": ctx.budget_usd,
        "has_decision": True,
        "schema_valid": schema_valid,
        "constraints_valid": constraints_valid,
        "evidence_valid": evidence_valid,
        "objective_valid": objective_valid,
        "overall_pass": overall_pass,
        "exact_gt_agreement": exact_gt,
        "allocation_l1_usd": l1_err,
        "verdict": verdict,
        "errors": {
            "schema": schema_errors,
            "constraints": constraint_errs,
            "evidence": evidence_all_errs,
            "objective": obj_errs,
        },
        "warnings": [*norm_notes, *ev_warnings],
    }


def _decisions_from_csv(csv_path: Path) -> tuple[list[str], dict[str, dict[str, Any]], list[str]]:
    """Read CSV rows into raw decision dicts (preserving CSV parse errors)."""
    if not csv_path.exists():
        return [], {}, [f"CSV file not found: {csv_path}"]
    errors: list[str] = []
    decisions: dict[str, dict[str, Any]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        if fieldnames != OUTPUT_CSV_COLUMNS:
            errors.append(f"Header mismatch: expected {OUTPUT_CSV_COLUMNS}, got {fieldnames}")
        for idx, row in enumerate(reader, start=1):
            cid = (row.get("case_id") or "").strip()
            if not cid:
                errors.append(f"Row {idx} missing case_id.")
                continue
            try:
                decisions[cid] = {
                    "case_id": cid,
                    "objective_interpretation": {
                        "primary_objective": "in_csv",
                        "success_event": "in_csv",
                        "secondary_constraint": "in_csv",
                        "budget_usd": 0.0,
                        "as_of": "1970-01-01",
                    },
                    "evidence_based_findings": [],
                    "allocations": json.loads(row["allocations_json"]),
                    "unallocated_budget_usd": float(row["unallocated_budget_usd"]),
                    "decision_metrics": json.loads(row["decision_metrics_json"]),
                    "creative_recommendations": json.loads(row["creative_recommendations_json"]),
                    "comparisons": json.loads(row["comparisons_json"]),
                    "evidence_refs": json.loads(row["evidence_refs_json"]),
                    "rationale": row.get("rationale") or "",
                }
            except Exception as exc:
                errors.append(f"Row {idx} ({cid}) JSON/numeric parse failure: {exc}")
    return fieldnames, decisions, errors


def evaluate_regression_samples(
    candidate_csv_path: Path | None = None,
    gold_csv_path: Path | None = None,
) -> dict[str, Any]:
    """Evaluate all 37 sample requests, strictly separating schema/constraint/evidence/objective/GT agreement."""
    gold_path = gold_csv_path or (REPO_ROOT / "dataset" / "sample_output.csv")
    cand_path = candidate_csv_path or gold_path
    sample_reqs = agent_main.load_sample_marketing_requests()
    expected_ids = [r["case_id"] for r in sample_reqs]

    _, cand_decisions, cand_parse_errs = _decisions_from_csv(cand_path)
    _, gold_decisions, _ = _decisions_from_csv(gold_path)

    csv_check = validate_output_csv(cand_path, expected_ids, include_samples=True)
    results: list[dict[str, Any]] = []
    with agent_main.dataset_connections() as conns:
        for req in sample_reqs:
            cid = req["case_id"]
            ctx = build_case_verification_context(cid, conns=conns, include_samples=True)
            cand_dec = cand_decisions.get(cid)
            if cand_dec is not None:
                cand_dec = dict(cand_dec)
                cand_dec["objective_interpretation"] = {
                    "primary_objective": req["objective"],
                    "success_event": req["success_event"] or req["campaign_id"],
                    "secondary_constraint": f"{req['secondary_metric']} {req['secondary_operator']} {req['secondary_limit_pct']}%",
                    "budget_usd": float(req["budget_usd"]),
                    "as_of": req["as_of"],
                }
            gold_dec = gold_decisions.get(cid)
            if gold_dec is not None:
                gold_dec = dict(gold_dec)
                gold_dec["objective_interpretation"] = {
                    "primary_objective": req["objective"],
                    "success_event": req["success_event"] or req["campaign_id"],
                    "secondary_constraint": f"{req['secondary_metric']} {req['secondary_operator']} {req['secondary_limit_pct']}%",
                    "budget_usd": float(req["budget_usd"]),
                    "as_of": req["as_of"],
                }
            results.append(evaluate_single_decision(cid, cand_dec, req, ctx, gold_decision=gold_dec))

    n = len(results)
    gt_compared = [r for r in results if r["exact_gt_agreement"] is not None]
    l1_vals = [r["allocation_l1_usd"] for r in results if r["allocation_l1_usd"] is not None]
    return {
        "dataset": "sample_37",
        "candidate_csv": str(cand_path),
        "gold_csv": str(gold_path),
        "csv_structural_valid": csv_check["valid"],
        "csv_parse_errors": cand_parse_errs,
        "total_cases": n,
        "present_rows": sum(1 for r in results if r["has_decision"]),
        "schema_valid_count": sum(1 for r in results if r["schema_valid"]),
        "constraints_valid_count": sum(1 for r in results if r["constraints_valid"]),
        "evidence_valid_count": sum(1 for r in results if r["evidence_valid"]),
        "objective_valid_count": sum(1 for r in results if r["objective_valid"]),
        "overall_pass_count": sum(1 for r in results if r["overall_pass"]),
        "exact_gt_agreement_count": sum(1 for r in gt_compared if r["exact_gt_agreement"]),
        "mean_allocation_l1_usd": round(sum(l1_vals) / len(l1_vals), 4) if l1_vals else None,
        "cases": results,
    }


def evaluate_production_run(
    output_csv_path: Path | None = None,
    run_dir: Path | None = None,
) -> dict[str, Any]:
    """Evaluate the 500 scored requests using outputs/output.csv and persisted checkpoint records."""
    csv_path = output_csv_path or (REPO_ROOT / "outputs" / "output.csv")
    store = CaseExecutionStore(run_dir=run_dir or DEFAULT_PRODUCTION_RUN_DIR)
    scored_reqs = agent_main.load_marketing_requests()
    expected_ids = [r["case_id"] for r in scored_reqs]
    ckpt = store.load_or_repair_checkpoint(expected_ids)

    csv_exists = csv_path.exists()
    _, csv_decisions, csv_parse_errs = _decisions_from_csv(csv_path) if csv_exists else ([], {}, [f"Missing {csv_path}"])
    csv_struct = (
        validate_output_csv(csv_path, expected_ids, include_samples=False)
        if csv_exists and len(csv_decisions) == len(expected_ids)
        else (
            {
                "valid": False,
                "file_exists": csv_exists,
                "header_errors": csv_parse_errs,
                "coverage_errors": [f"Expected {len(expected_ids)} scored rows in output.csv, found {len(csv_decisions)}."],
                "validated_rows": len(csv_decisions),
                "failed_rows_count": len(expected_ids) - len(csv_decisions),
            }
        )
    )

    per_case: list[dict[str, Any]] = []
    usage_by_model: dict[str, dict[str, int]] = {}
    with agent_main.dataset_connections() as conns:
        for req in scored_reqs:
            cid = req["case_id"]
            rec = store.load_case(cid)
            if rec and rec.get("model"):
                mname = rec["model"]
                bucket = usage_by_model.setdefault(
                    mname,
                    {"cases_attributed": 0, "agent_turns": 0, "multimodal_calls": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
                )
                u = rec.get("usage") or {}
                bucket["cases_attributed"] += 1
                bucket["agent_turns"] += int(u.get("agent_turns") or 0)
                bucket["multimodal_calls"] += int(u.get("multimodal_calls") or 0)
                bucket["input_tokens"] += int(u.get("combined_input_tokens") or 0)
                bucket["output_tokens"] += int(u.get("combined_output_tokens") or 0)
                bucket["total_tokens"] += int(u.get("combined_total_tokens") or 0)

            dec = (rec or {}).get("final_decision")
            if dec is None and cid in csv_decisions:
                dec = dict(csv_decisions[cid])
                dec["objective_interpretation"] = {
                    "primary_objective": req["objective"],
                    "success_event": req["success_event"] or req["campaign_id"],
                    "secondary_constraint": f"{req['secondary_metric']} {req['secondary_operator']} {req['secondary_limit_pct']}%",
                    "budget_usd": float(req["budget_usd"]),
                    "as_of": req["as_of"],
                }

            if dec is None:
                status = (rec or {}).get("execution_status") or "pending"
                fail_reason = (rec or {}).get("failure_reason")
                per_case.append(
                    {
                        "case_id": cid,
                        "campaign_id": req["campaign_id"],
                        "objective": req["objective"],
                        "execution_status": status,
                        "verdict": "FAIL_NOT_COMPLETED" if status == "failed" else "PENDING_NOT_EXECUTED",
                        "overall_pass": False,
                        "failure_reason": fail_reason,
                    }
                )
            else:
                ctx = build_case_verification_context(cid, conns=conns, include_samples=False)
                ev = evaluate_single_decision(cid, dec, req, ctx, gold_decision=None)
                ev["execution_status"] = "completed"
                per_case.append(ev)

    completed_evals = [c for c in per_case if c.get("has_decision")]
    return {
        "evaluated_at": utc_now_iso(),
        "output_csv_path": str(csv_path),
        "run_dir": str(store.run_dir),
        "total_scored_cases": len(scored_reqs),
        "csv_row_count": len(csv_decisions),
        "csv_complete_500": len(csv_decisions) == 500 and bool(csv_struct.get("valid")),
        "csv_validation_summary": csv_struct,
        "checkpoint_counts": ckpt.get("counts"),
        "last_probe": ckpt.get("last_probe"),
        "evaluated_completed_rows": len(completed_evals),
        "passed_overall": sum(1 for c in completed_evals if c.get("overall_pass")),
        "usage_by_model": usage_by_model,
        "per_case": per_case,
    }


def write_official_evaluation_markdown(
    prod_eval: dict[str, Any],
    sample_regression: dict[str, Any],
    dest_path: Path | None = None,
) -> Path:
    """Write `code/evaluation/evaluation.md` with honest scored-case verdicts + sample regression metrics."""
    out = dest_path or (EVAL_DIR / "evaluation.md")
    counts = prod_eval.get("checkpoint_counts") or {"completed": 0, "failed": 0, "pending": 500}
    last_probe = prod_eval.get("last_probe") or {}
    lines = [
        "# Official Campaign Allocation Evaluator Report",
        "",
        f"- **Generated at:** `{prod_eval['evaluated_at']}`",
        f"- **Scored dataset cases:** `{prod_eval['total_scored_cases']}` (`dataset/marketing_requests.csv`)",
        f"- **Root `output.csv` status:** present=`{Path(prod_eval['output_csv_path']).exists()}`, rows=`{prod_eval['csv_row_count']}`, complete_500=`{prod_eval['csv_complete_500']}`",
        f"- **Production checkpoint state (`{prod_eval['run_dir']}`):** completed=`{counts.get('completed', 0)}`, failed=`{counts.get('failed', 0)}`, pending=`{counts.get('pending', 500)}`",
        f"- **Latest live API probe:** `{json.dumps(last_probe, ensure_ascii=False)}`",
        f"- **Scored overall pass rate:** `{prod_eval['passed_overall']} / {prod_eval['total_scored_cases']}` (cannot claim full scored completion while `{counts.get('pending', 500)}` cases remain pending)",
        "",
        "## Sample Baseline & Evaluator Regression (`37 / 37` Sample Requests vs. `sample_output.csv`)",
        "",
        "| Dimension | Passed / Total | Notes |",
        "| --- | ---: | --- |",
        f"| CSV Structural Validity | `{sample_regression['csv_structural_valid']}` | `dataset/sample_output.csv` |",
        f"| JSON / Schema Valid | `{sample_regression['schema_valid_count']} / {sample_regression['total_cases']}` | Independent structural check |",
        f"| Hard Constraints Valid (Budget, Eligibility, Caps, Secondary) | `{sample_regression['constraints_valid_count']} / {sample_regression['total_cases']}` | `$1e-6` tolerance & DB allowlists |",
        f"| Evidence & Temporal Cutoff Valid (`<= as_of`) | `{sample_regression['evidence_valid_count']} / {sample_regression['total_cases']}` | Source IDs, client/peer, numbers, NULL/pending |",
        f"| Primary Objective Consistency Valid | `{sample_regression['objective_valid_count']} / {sample_regression['total_cases']}` | `cost_per_outcome`, `net_value`, `max_confirmed_outcomes` |",
        f"| Overall Evaluator Pass (`37`-sample reference) | `{sample_regression['overall_pass_count']} / {sample_regression['total_cases']}` | Combines schema + constraints + evidence + objective |",
        f"| Exact Ground-Truth Match (post-hoc sanity vs self) | `{sample_regression['exact_gt_agreement_count']} / {sample_regression['total_cases']}` | L1 error `{sample_regression['mean_allocation_l1_usd']}` |",
        "",
        "## Scored Case Verdicts (`500` Requests in `dataset/marketing_requests.csv`)",
        "",
        "| `case_id` | `campaign_id` | `objective` | Execution Status | Evaluator Verdict | Details |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in prod_eval["per_case"]:
        if item.get("has_decision"):
            det = (
                f"schema={item['schema_valid']}, constraints={item['constraints_valid']}, "
                f"evidence={item['evidence_valid']}, objective={item['objective_valid']}"
            )
        else:
            det = " ".join(str(item.get("failure_reason") or "Not executed (awaiting live Gemini API availability)").splitlines())
        lines.append(
            f"| `{item['case_id']}` | `{item['campaign_id']}` | `{item['objective']}` | "
            f"`{item['execution_status']}` | `{item['verdict']}` | {det} |"
        )
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return out


def _collect_historical_sample_usage() -> list[dict[str, Any]]:
    """Collect verified non-ML model/token usage from persisted pre-finalisation traces on disk."""
    rows: list[dict[str, Any]] = []
    # 1. Context strategy comparison (10 runs)
    csc_path = REPO_ROOT / "experiments" / "comparisons" / "context_strategy_comparison.json"
    if csc_path.exists():
        data = json.loads(csc_path.read_text(encoding="utf-8"))
        for strat_key, label in (("approach_A", "Context Strategy Exp — Approach A"), ("approach_B", "Context Strategy Exp — Approach B")):
            agg = data.get(strat_key) or {}
            rows.append({
                "suite": label,
                "model": data.get("model"),
                "runs": agg.get("runs", 0),
                "calls": agg.get("total_agent_turns", 0),
                "input_tokens": agg.get("total_input_tokens", 0),
                "output_tokens": agg.get("total_output_tokens", 0),
                "total_tokens": agg.get("total_tokens", 0),
                "multimodal_tokens": agg.get("total_multimodal_tokens", 0),
            })

    # 2. Validation sample runs (16 traces)
    vsr_dir = REPO_ROOT / "experiments" / "validation_pilot" / "validation_sample_runs"
    if vsr_dir.exists():
        by_m: dict[str, dict[str, int]] = {}
        for p in sorted(vsr_dir.glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            u = d.get("usage") or {}
            m = d.get("model") or "unknown"
            b = by_m.setdefault(m, {"runs": 0, "calls": 0, "input": 0, "output": 0, "total": 0, "mm": 0})
            b["runs"] += 1
            b["calls"] += int(u.get("agent_turns") or 0)
            b["input"] += int(u.get("combined_input_tokens") or 0)
            b["output"] += int(u.get("combined_output_tokens") or 0)
            b["total"] += int(u.get("combined_total_tokens") or 0)
            b["mm"] += int(u.get("multimodal_total_tokens") or 0)
        for m, b in sorted(by_m.items()):
            rows.append({
                "suite": "Validation Sample Runs (Approach A)",
                "model": m,
                "runs": b["runs"],
                "calls": b["calls"],
                "input_tokens": b["input"],
                "output_tokens": b["output"],
                "total_tokens": b["total"],
                "multimodal_tokens": b["mm"],
            })
    return rows


def write_usage_report_markdown(
    prod_eval: dict[str, Any],
    dest_path: Path | None = None,
) -> Path:
    """Write `code/evaluation/usage_report.md` honestly covering production & recorded sample runs."""
    out = dest_path or (EVAL_DIR / "usage_report.md")
    prod_usage = prod_eval.get("usage_by_model") or {}
    prod_cases_run = sum(v["cases_attributed"] for v in prod_usage.values())
    prod_calls = sum(v["agent_turns"] + v["multimodal_calls"] for v in prod_usage.values())
    prod_in = sum(v["input_tokens"] for v in prod_usage.values())
    prod_out = sum(v["output_tokens"] for v in prod_usage.values())
    prod_tot = sum(v["total_tokens"] for v in prod_usage.values())
    avg_tok = round(prod_tot / prod_cases_run, 2) if prod_cases_run > 0 else 0.0

    lines = [
        "# Token Usage & Cost Report",
        "",
        f"- **Generated at:** `{prod_eval['evaluated_at']}`",
        f"- **Provider:** Google Gemini Developer API (`google-genai` SDK, Free Tier)",
        f"- **Production 500-Case Run Status:** `{prod_eval['evaluated_completed_rows']} / {prod_eval['total_scored_cases']}` completed (`{prod_cases_run}` persisted attempted runs)",
        f"- **Total Production Model Calls (Agent + Multimodal):** `{prod_calls}`",
        f"- **Total Production Input / Output / Total Tokens:** `{prod_in}` / `{prod_out}` / `{prod_tot}`",
        f"- **Average Tokens per Executed Scored Request:** `{avg_tok}` (`N/A` over 500 unexecuted requests until live API resumes)",
        "- **Observed Actual Cost:** `$0.00` (Free Tier key; paid-tier cost rates not estimated without verified pricing table)",
        "",
        "## Production Breakdown by Model",
        "",
    ]
    if prod_usage:
        lines.extend([
            "| Model | Cases | Agent Turns | Multimodal Calls | Input Tokens | Output Tokens | Total Tokens | Cost (Free Tier) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for mname, u in sorted(prod_usage.items()):
            lines.append(
                f"| `{mname}` | {u['cases_attributed']} | {u['agent_turns']} | {u['multimodal_calls']} | "
                f"{u['input_tokens']} | {u['output_tokens']} | {u['total_tokens']} | `$0.00` |"
            )
    else:
        lines.append("No production scored cases executed yet because the live Gemini API probe failed (`503 UNAVAILABLE` / quota exhaustion). No token charges incurred.")

    hist = _collect_historical_sample_usage()
    lines.extend([
        "",
        "## Recorded Non-Production Sample & Experiment Runs on Disk (Reference Only)",
        "",
        "| Suite | Model | Runs | Agent Turns | Input Tokens | Output Tokens | Total Tokens | Multimodal Tokens |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for r in hist:
        lines.append(
            f"| {r['suite']} | `{r['model']}` | {r['runs']} | {r['calls']} | "
            f"{r['input_tokens']} | {r['output_tokens']} | {r['total_tokens']} | {r['multimodal_tokens']} |"
        )
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return out


def run_all_evaluations(
    output_csv_path: Path | None = None,
    run_dir: Path | None = None,
) -> dict[str, Any]:
    """Run both scored production evaluation and 37-sample baseline regression evaluation."""
    prod_eval = evaluate_production_run(output_csv_path=output_csv_path, run_dir=run_dir)
    sample_reg = evaluate_regression_samples()
    eval_md = write_official_evaluation_markdown(prod_eval, sample_reg)
    usage_md = write_usage_report_markdown(prod_eval)
    return {
        "evaluation_md": str(eval_md),
        "usage_report_md": str(usage_md),
        "production_summary": {k: v for k, v in prod_eval.items() if k != "per_case"},
        "sample_regression_summary": {k: v for k, v in sample_reg.items() if k != "cases"},
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Official Marketing Agent Evaluator")
    parser.add_argument("--output-csv", type=Path, default=REPO_ROOT / "outputs" / "output.csv")
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_PRODUCTION_RUN_DIR)
    args = parser.parse_args(list(argv) if argv is not None else None)
    summary = run_all_evaluations(output_csv_path=args.output_csv, run_dir=args.run_dir)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
