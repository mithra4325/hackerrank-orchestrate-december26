"""Runner for complete validation/reliability verification (unit + 37 samples + repeated runs)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
import time
import unittest

CODE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = CODE_DIR.parent
EVAL_DIR = CODE_DIR / "evaluation"
EXP_DIR = REPO_ROOT / "experiments"
SAMPLES_TRACE_DIR = EXP_DIR / "validation_pilot" / "validation_sample_runs"
REPEATS_TRACE_DIR = EXP_DIR / "validation_pilot" / "validation_repeated_runs"

for _p in (CODE_DIR, REPO_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from google import genai
from google.genai import types as genai_types
import main as agent_main  # noqa: E402
from validation import run_validated_agent, validate_output_csv, write_validated_output_csv  # noqa: E402
from tests import test_suite as ts  # noqa: E402


def run_unit_and_integration_tests() -> dict:
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(ts)
    runner = unittest.TextTestRunner(verbosity=2)
    res = runner.run(suite)
    return {
        "tests_run": res.testsRun,
        "failures": len(res.failures),
        "errors": len(res.errors),
        "passed": res.wasSuccessful(),
        "failed_cases": [str(t[0]) for t in res.failures + res.errors],
    }


def run_all_37_sample_cases(max_api_retries: int = 2, max_regenerations: int = 2) -> dict:
    SAMPLES_TRACE_DIR.mkdir(parents=True, exist_ok=True)
    reqs = agent_main.load_sample_marketing_requests()
    client = genai.Client(
        api_key=agent_main.load_gemini_api_key(),
        http_options=genai_types.HttpOptions(timeout=60000),
    )
    primary = agent_main.select_free_tier_gemini_model(client)
    avail = agent_main.list_available_gemini_models(client)
    fallbacks = [m for m in ("models/gemini-3.1-flash-lite",) if m in avail and m != primary]

    results = []
    with agent_main.dataset_connections() as conns:
        for idx, req in enumerate(reqs, start=1):
            cid = req["case_id"]
            out_path = SAMPLES_TRACE_DIR / f"{cid}.json"
            if out_path.exists():
                rec = json.loads(out_path.read_text(encoding="utf-8"))
            else:
                t0 = time.time()
                rec = run_validated_agent(
                    case_id=cid,
                    context_strategy="A",
                    client=client,
                    primary_model=primary,
                    fallback_models=fallbacks,
                    max_tool_calls=16,
                    max_api_retries=max_api_retries,
                    max_regenerations=max_regenerations,
                    allow_auto_correct_capacity=True,
                    include_samples=True,
                    conns=conns,
                )
                rec["elapsed_seconds"] = round(time.time() - t0, 2)
                out_path.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
                time.sleep(3.0)
            results.append(rec)
            print(
                f"[{idx:2d}/37] {cid}: status={rec['status']} | model={rec.get('model')} | "
                f"regen={rec['recovery']['regeneration_attempts']} | "
                f"retries={len(rec['recovery']['api_retries'])} | "
                f"switches={len(rec['recovery']['model_switches'])}",
                flush=True,
            )

    passing_decisions = [r["decision"] for r in results if r["status"] == "passed" and r["decision"]]
    passing_ids = [d["case_id"] for d in passing_decisions]
    sample_csv_path = EVAL_DIR / "validation_sample_output.csv"
    csv_check = write_validated_output_csv(
        decisions=passing_decisions,
        output_path=sample_csv_path,
        expected_case_ids=passing_ids,
        include_samples=True,
    ) if passing_decisions else {"valid": False, "validated_rows": 0}

    return {
        "total_cases": len(results),
        "primary_model": primary,
        "fallback_models": fallbacks,
        "passed_count": sum(1 for r in results if r["status"] == "passed"),
        "failed_count": sum(1 for r in results if r["status"] == "failed"),
        "first_try_passed": sum(
            1 for r in results if r["status"] == "passed" and r["recovery"]["regeneration_attempts"] == 0
        ),
        "passed_after_regeneration": sum(
            1 for r in results if r["status"] == "passed" and r["recovery"]["regeneration_attempts"] > 0
        ),
        "total_regenerations": sum(r["recovery"]["regeneration_attempts"] for r in results),
        "total_api_retries": sum(len(r["recovery"]["api_retries"]) for r in results),
        "total_model_switches": sum(len(r["recovery"]["model_switches"]) for r in results),
        "total_auto_corrections": sum(
            len((r.get("validation_report") or {}).get("auto_corrections", [])) for r in results
        ),
        "csv_validation_passing_subset": csv_check,
        "failed_details": [
            {
                "case_id": r["case_id"],
                "error": r.get("error"),
                "validation_history": r.get("recovery", {}).get("validation_history", []),
            }
            for r in results
            if r["status"] == "failed"
        ],
        "per_case_summary": [
            {
                "case_id": r["case_id"],
                "status": r["status"],
                "model": r.get("model"),
                "regenerations": r["recovery"]["regeneration_attempts"],
                "api_retries": len(r["recovery"]["api_retries"]),
                "model_switches": len(r["recovery"]["model_switches"]),
                "auto_corrections": (r.get("validation_report") or {}).get("auto_corrections", []),
                "total_tokens": (r.get("usage") or {}).get("combined_total_tokens", 0),
                "error": r.get("error"),
            }
            for r in results
        ],
    }


def run_repeated_consistency_tests() -> dict:
    REPEATS_TRACE_DIR.mkdir(parents=True, exist_ok=True)
    client = genai.Client(
        api_key=agent_main.load_gemini_api_key(),
        http_options=genai_types.HttpOptions(timeout=60000),
    )
    primary = agent_main.select_free_tier_gemini_model(client)
    avail = agent_main.list_available_gemini_models(client)
    fallbacks = [m for m in ("models/gemini-3.1-flash-lite",) if m in avail and m != primary]

    target_cases = ["case_01", "case_12", "case_32"]
    summary = []
    with agent_main.dataset_connections() as conns:
        for cid in target_cases:
            runs = []
            for rep_idx in (1, 2):
                p = REPEATS_TRACE_DIR / f"{cid}_rep_{rep_idx}.json"
                if p.exists():
                    r = json.loads(p.read_text(encoding="utf-8"))
                else:
                    r = run_validated_agent(
                        case_id=cid,
                        context_strategy="A",
                        client=client,
                        primary_model=primary,
                        fallback_models=fallbacks,
                        max_tool_calls=16,
                        max_api_retries=2,
                        max_regenerations=2,
                        include_samples=True,
                        conns=conns,
                    )
                    p.write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
                    time.sleep(1.0)
                allocs = {
                    f"{a.get('ad_variant_id')}@{a['scope']['scope_id']}": a.get("allocation_usd")
                    for a in ((r.get("decision") or {}).get("allocations") or [])
                }
                runs.append({"rep": rep_idx, "status": r["status"], "allocs": allocs, "unalloc": (r.get("decision") or {}).get("unallocated_budget_usd")})
            consistent = runs[0]["status"] == runs[1]["status"] == "passed" and runs[0]["allocs"] == runs[1]["allocs"]
            summary.append({"case_id": cid, "consistent_allocations": consistent, "runs": runs})
    return {"cases": summary}


if __name__ == "__main__":
    print("=== 1. UNIT / BOUNDARY / NEGATIVE / REGRESSION / FAILURE-INJECTION ===")
    unit_res = run_unit_and_integration_tests()
    print(json.dumps(unit_res, indent=2), flush=True)

    print("\n=== 2. GOLD SAMPLE_OUTPUT.CSV VALIDATION (37 CASES) ===")
    s_ids = [r["case_id"] for r in csv.DictReader(open(REPO_ROOT / "dataset" / "sample_marketing_requests.csv", encoding="utf-8"))]
    gold_csv_res = validate_output_csv(REPO_ROOT / "dataset" / "sample_output.csv", s_ids, include_samples=True)
    print(json.dumps({"valid": gold_csv_res["valid"], "validated_rows": gold_csv_res["validated_rows"], "failed": gold_csv_res["failed_rows_count"]}, indent=2), flush=True)

    print("\n=== 3. ALL 37 SAMPLE CASES LIVE VALIDATED RUN ===")
    live_37 = run_all_37_sample_cases()
    print(json.dumps({k: v for k, v in live_37.items() if k != "per_case_summary"}, indent=2), flush=True)

    print("\n=== 4. REPEATED-RUN CONSISTENCY (3 CASES x 2 RUNS) ===")
    rep_res = run_repeated_consistency_tests()
    print(json.dumps(rep_res, indent=2), flush=True)

    full_out = {
        "unit_and_integration": unit_res,
        "gold_sample_output_csv_validation": {
            "valid": gold_csv_res["valid"],
            "validated_rows": gold_csv_res["validated_rows"],
            "failed_rows_count": gold_csv_res["failed_rows_count"],
        },
        "live_37_sample_cases": live_37,
        "repeated_run_consistency": rep_res,
    }
    (EVAL_DIR / "validation_reliability_results.json").write_text(
        json.dumps(full_out, indent=2, ensure_ascii=False),
        encoding="utf-8",
        newline="\n",
    )
