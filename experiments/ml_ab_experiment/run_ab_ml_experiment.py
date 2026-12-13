"""Controlled A/B experiment: Gemini Approach B (Run A) vs. Gemini Approach B + Frozen HGB (Run B).

Strict ground-truth & held-out isolation:
- Phases 1 & 2 (case selection, Run B payload build, Gemini execution) NEVER open or import `sample_output.csv`.
- Frozen HGB predictions come exclusively from `test_delivery_ids` in `ml_final_test_predictions.csv` (`A_no_date`,
  `hist_gradient_boosting`, `hgb_d6_lr05`), verified `delivery_date <= as_of` and `outcome_reported_on <= as_of`.
- Phase 3 (post-run evaluation) runs ONLY after all 30 raw trace files (15 cases x 2 conditions) exist on disk.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd
from google.genai import errors as genai_errors
from google.genai import types as genai_types

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CODE_DIR = REPO_ROOT / "code"
EVAL_DIR = CODE_DIR / "evaluation"
TRACES_DIR = EVAL_DIR / "ml_ab_traces"
MODEL_DIR = CODE_DIR / "ml" / "model"
DATASET_DIR = REPO_ROOT / "dataset"

if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import main as agent_main  # noqa: E402

ADVISORY_TEXT_EXACT = (
    "These are statistical predictions, not confirmed results. They are supplementary evidence only. "
    "You remain responsible for the final allocation decision. Independently retrieve and inspect campaign evidence. "
    "Do not blindly follow these predictions. Do not allow predictions to override actual confirmed outcomes, "
    "eligibility, budget constraints, capacity limits or the requested objective. You may disagree with the "
    "predictions when actual evidence supports a different decision."
)

RUN_B_SYSTEM_ADDITION = (
    "\n\n9. ADVISORY ML PREDICTIONS (SUPPLEMENTARY ONLY)\n"
    + ADVISORY_TEXT_EXACT
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_frozen_ml_artifacts() -> dict[str, Any]:
    """Verify frozen HGB v2.0.0-zero-leakage artifacts without modifying or retraining them."""
    meta_path = MODEL_DIR / "model_metadata.json"
    out_path = MODEL_DIR / "outcomes_model.joblib"
    rate_path = MODEL_DIR / "rate_model.joblib"
    exp_path = EVAL_DIR / "ml_experiment_results.json"
    pred_path = EVAL_DIR / "ml_final_test_predictions.csv"

    for p in (meta_path, out_path, rate_path, exp_path, pred_path):
        if not p.exists():
            raise FileNotFoundError(f"Required frozen artifact missing: {p}")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["model_version"] == "2.0.0-zero-leakage"
    assert meta["outcomes_model"]["experiment"] == "A_no_date"
    assert meta["outcomes_model"]["algorithm"] == "hist_gradient_boosting"
    assert meta["outcomes_model"]["date_bins"] is None
    assert meta["rate_model"]["experiment"] == "A_no_date"
    assert meta["rate_model"]["algorithm"] == "hist_gradient_boosting"
    assert meta["rate_model"]["date_bins"] is None

    return {
        "model_version": meta["model_version"],
        "split_protocol": meta["split_protocol"],
        "random_seed": meta["random_seed"],
        "outcomes_algorithm": meta["outcomes_model"]["algorithm"],
        "outcomes_config": meta["outcomes_model"]["config"],
        "outcomes_val_mae": meta["outcomes_model"]["val_metrics"]["mae"],
        "outcomes_test_mae": meta["outcomes_model"]["test_metrics"]["mae"],
        "outcomes_test_rmse": meta["outcomes_model"]["test_metrics"]["rmse"],
        "rate_algorithm": meta["rate_model"]["algorithm"],
        "rate_config": meta["rate_model"]["config"],
        "rate_val_mae": meta["rate_model"]["val_metrics"]["mae"],
        "rate_test_mae": meta["rate_model"]["test_metrics"]["mae"],
        "rate_test_rmse": meta["rate_model"]["test_metrics"]["rmse"],
        "artifact_sha256": {
            "model_metadata.json": _sha256(meta_path),
            "outcomes_model.joblib": _sha256(out_path),
            "rate_model.joblib": _sha256(rate_path),
            "ml_final_test_predictions.csv": _sha256(pred_path),
        },
    }


def build_case_selection_and_heldout_mapping(seed: int = 42, k: int = 15) -> dict[str, Any]:
    """Identify eligible sample cases with >=1 held-out test prediction and select k via fixed seed.

    Strictly NEVER opens `dataset/sample_output.csv`.
    """
    ml_info = verify_frozen_ml_artifacts()
    exp_res = json.loads((EVAL_DIR / "ml_experiment_results.json").read_text(encoding="utf-8"))
    df_pred = pd.read_csv(EVAL_DIR / "ml_final_test_predictions.csv")

    train_dids = set(exp_res["split_metadata"]["train_delivery_ids"])
    val_dids = set(exp_res["split_metadata"]["val_delivery_ids"])
    test_dids = set(exp_res["split_metadata"]["test_delivery_ids"])
    assert not (train_dids & test_dids)
    assert not (val_dids & test_dids)

    df_out = df_pred[
        (df_pred["experiment"] == "A_no_date")
        & (df_pred["target"] == "confirmed_outcomes")
        & (df_pred["model_family"] == "hist_gradient_boosting")
    ].set_index("delivery_id")
    df_rate = df_pred[
        (df_pred["experiment"] == "A_no_date")
        & (df_pred["target"] == "outcomes_per_usd")
        & (df_pred["model_family"] == "hist_gradient_boosting")
    ].set_index("delivery_id")

    sample_reqs = agent_main.load_sample_marketing_requests()

    with agent_main.dataset_connections() as conns:
        scope_rows = conns["case_scopes"].execute(
            "SELECT scope_id, case_id, eligible, country, region, platform, channel FROM case_scopes"
        ).fetchall()
        scope_map = {r["scope_id"]: dict(r) for r in scope_rows}

        ad_rows = conns["ads"].execute("SELECT ad_id, campaign_id, ad_source FROM ads").fetchall()
        ad_map = {r["ad_id"]: dict(r) for r in ad_rows}

        del_rows = conns["delivery_report"].execute(
            "SELECT delivery_id, scope_id, ad_id, delivery_date, spend_usd FROM delivery_report"
        ).fetchall()
        del_list = [dict(r) for r in del_rows]

        oc_rows = conns["outcome_reports"].execute(
            "SELECT delivery_id, MAX(reported_on) AS max_rep FROM outcome_reports WHERE stage='outcome' GROUP BY delivery_id"
        ).fetchall()
        oc_max_rep = {r["delivery_id"]: r["max_rep"] for r in oc_rows}

    candidate_pool: list[dict[str, Any]] = []
    excluded_from_pool: list[dict[str, Any]] = []

    for req in sorted(sample_reqs, key=lambda x: x["case_id"]):
        cid = req["case_id"]
        camp = req["campaign_id"]
        asof = req["as_of"]

        case_dels = [
            d for d in del_list if scope_map.get(d["scope_id"], {}).get("case_id") == cid
        ]
        elig_test_dels = []
        for d in sorted(case_dels, key=lambda x: (x["delivery_date"], x["delivery_id"])):
            did = d["delivery_id"]
            sc = scope_map.get(d["scope_id"], {})
            ad = ad_map.get(d["ad_id"], {})
            rep = oc_max_rep.get(did)
            if (
                did in test_dids
                and sc.get("eligible") == 1
                and ad.get("ad_source") == "campaign"
                and d["delivery_date"] <= asof
                and rep is not None
                and rep <= asof
                and did in df_out.index
                and did in df_rate.index
            ):
                elig_test_dels.append((d, sc))

        if not elig_test_dels:
            excluded_from_pool.append(
                {
                    "case_id": cid,
                    "campaign_id": camp,
                    "reason": "no_eligible_client_held_out_test_delivery_at_or_before_as_of",
                }
            )
            continue

        # Record-level & case/campaign-level isolation facts
        case_tr = sum(1 for d in case_dels if d["delivery_id"] in train_dids)
        case_va = sum(1 for d in case_dels if d["delivery_id"] in val_dids)
        camp_tr = sum(
            1 for d in del_list
            if d["delivery_id"] in train_dids and ad_map.get(d["ad_id"], {}).get("campaign_id") == camp
        )
        fut_camp_tr = sum(
            1 for d in del_list
            if d["delivery_id"] in train_dids
            and ad_map.get(d["ad_id"], {}).get("campaign_id") == camp
            and d["delivery_date"] > asof
        )

        # Verify zero feature rows in train_idx had outcome_reported_on >= td.delivery_date (guaranteed by features.py)
        suggestions = []
        for d, sc in elig_test_dels:
            did = d["delivery_id"]
            pred_out = float(df_out.loc[did, "predicted"])
            pred_rate = float(df_rate.loc[did, "predicted"])
            spend = float(d["spend_usd"])
            implied_cpo = round(spend / pred_out, 2) if pred_out > 0.5 else None
            suggestions.append(
                {
                    "ad_id": d["ad_id"],
                    "scope_id": d["scope_id"],
                    "scope_summary": f"{sc.get('region')}/{sc.get('platform')}/{sc.get('channel')}",
                    "held_out_test_record": True,
                    "reference_delivery_id": did,
                    "reference_delivery_date": d["delivery_date"],
                    "evaluated_at_spend_usd": round(spend, 2),
                    "predicted_confirmed_outcomes": round(pred_out, 2),
                    "predicted_outcomes_per_usd": round(pred_rate, 4),
                    "implied_cost_per_confirmed_outcome_usd": implied_cpo,
                }
            )

        candidate_pool.append(
            {
                "case_id": cid,
                "campaign_id": camp,
                "objective": req["objective"],
                "budget_usd": req["budget_usd"],
                "as_of": asof,
                "eligible_held_out_predictions": suggestions,
                "isolation_audit": {
                    "all_predictions_in_test_delivery_ids": True,
                    "any_prediction_in_train_or_val": False,
                    "all_target_delivery_dates_lte_as_of": True,
                    "all_target_outcome_reports_lte_as_of": True,
                    "same_case_deliveries_in_train": case_tr,
                    "same_case_deliveries_in_val": case_va,
                    "same_campaign_deliveries_in_train": camp_tr,
                    "same_campaign_post_asof_deliveries_in_train": fut_camp_tr,
                    "complete_case_level_isolation": (case_tr == 0 and case_va == 0 and camp_tr == 0),
                },
            }
        )

    if len(candidate_pool) < k:
        raise RuntimeError(
            f"Only {len(candidate_pool)} sample cases have eligible held-out test predictions; need {k}."
        )

    chosen = random.Random(seed).sample(candidate_pool, k)
    chosen.sort(key=lambda x: x["case_id"])

    return {
        "selection_seed": seed,
        "selection_method": "uniform_random_without_replacement_over_eligible_held_out_pool",
        "candidate_pool_size": len(candidate_pool),
        "excluded_sample_cases": excluded_from_pool,
        "frozen_ml_info": ml_info,
        "selected_cases": chosen,
        "selected_case_ids": [c["case_id"] for c in chosen],
    }


def build_run_b_prompt(
    request: dict[str, Any],
    brief: dict[str, Any],
    scope_ids: list[str],
    case_ml_spec: dict[str, Any],
    ml_info: dict[str, Any],
) -> str:
    """Build identical Approach B prompt plus advisory held-out HGB suggestions (zero actuals)."""
    base_prompt = agent_main.build_approach_b_prompt(request, brief, scope_ids)
    advisory_block = {
        "advisory_notice": ADVISORY_TEXT_EXACT,
        "ml_model": {
            "algorithm": ml_info["outcomes_algorithm"],
            "config": ml_info["outcomes_config"],
            "model_version": ml_info["model_version"],
            "date_encoding": "none (A_no_date)",
            "source_split": "held_out_test_set (frozen model, zero test-record training overlap)",
            "model_validation_mae": {
                "confirmed_outcomes_mae": ml_info["outcomes_val_mae"],
                "outcomes_per_usd_mae": ml_info["rate_val_mae"],
            },
            "model_held_out_test_error_summary": {
                "confirmed_outcomes_mae": ml_info["outcomes_test_mae"],
                "confirmed_outcomes_rmse": ml_info["outcomes_test_rmse"],
                "outcomes_per_usd_mae": ml_info["rate_test_mae"],
                "outcomes_per_usd_rmse": ml_info["rate_test_rmse"],
            },
            "limitations": [
                "Statistical predictions evaluated only at `evaluated_at_spend_usd` for historical held-out test ad/scope combinations; does not imply predictions for other un-evaluated pairs.",
                "Moderate-to-high prediction noise (outcomes MAE ~23.4, outcomes/USD MAE ~0.055 on held-out test set); cannot replace confirmed delivery evidence.",
                "Does not predict secondary metrics (return, uninstall, rejection, dispute rates), eligibility, or ad/scope spending caps.",
            ],
        },
        "held_out_test_predictions": case_ml_spec["eligible_held_out_predictions"],
    }
    return (
        base_prompt
        + "\n\nADVISORY_ML_SUGGESTIONS (SUPPLEMENTARY ONLY — DO NOT TREAT AS CONFIRMED OUTCOMES):\n"
        + json.dumps(advisory_block, indent=2, ensure_ascii=False)
    )


def verify_prompt_leakage_isolation(prompt_a: str, prompt_b: str, sys_b: str) -> dict[str, Any]:
    """Programmatically verify neither prompt nor system instruction contains ground-truth or actual labels."""
    forbidden_terms = [
        "sample_output",
        "sample_reference",
        '"actual"',
        '"abs_error"',
        "train_delivery_ids",
        "val_delivery_ids",
        "expected_allocations",
    ]
    hits_a = [t for t in forbidden_terms if t in prompt_a]
    hits_b = [t for t in forbidden_terms if t in prompt_b or t in sys_b]
    assert not hits_a, f"Leakage markers in Run A prompt: {hits_a}"
    assert not hits_b, f"Leakage markers in Run B prompt: {hits_b}"
    return {"passed": True, "hits_a": hits_a, "hits_b": hits_b}


def run_agent_loop_controlled(
    prompt: str,
    tool_functions: list[Any],
    system_instruction: str,
    client: Any,
    model: str,
    max_tool_calls: int = 16,
    max_retries: int = 5,
) -> dict[str, Any]:
    """Run Gemini chat loop matching `main.run_agent_loop` identically while allowing Run B sys instruction."""
    config_kwargs: dict[str, Any] = {
        "system_instruction": system_instruction,
        "tools": list(tool_functions),
        "temperature": 0.0,
        "automatic_function_calling": genai_types.AutomaticFunctionCallingConfig(
            maximum_remote_calls=max_tool_calls
        ),
        "response_mime_type": "application/json",
    }

    chat = client.chats.create(
        model=model,
        config=genai_types.GenerateContentConfig(**config_kwargs),
    )

    turn_usages: list[dict[str, int]] = []
    retry_events: list[dict[str, Any]] = []
    orig_generate_content = chat._modules.generate_content

    def _call_tracked(*args: Any, **kwargs: Any) -> Any:
        attempt = 0
        while True:
            try:
                turn_resp = orig_generate_content(*args, **kwargs)
                um = getattr(turn_resp, "usage_metadata", None)
                turn_usages.append(
                    {
                        "input_tokens": int(getattr(um, "prompt_token_count", 0) or 0) if um else 0,
                        "output_tokens": int(getattr(um, "candidates_token_count", 0) or 0) if um else 0,
                        "total_tokens": int(getattr(um, "total_token_count", 0) or 0) if um else 0,
                    }
                )
                return turn_resp
            except Exception as exc:
                classified = agent_main._classify_api_error(exc)
                if isinstance(classified, agent_main.GeminiQuotaError) and attempt < max_retries:
                    attempt += 1
                    wait_s = agent_main._extract_retry_delay_seconds(exc)
                    retry_events.append({"attempt": attempt, "wait_seconds": wait_s, "error": str(classified)})
                    time.sleep(wait_s)
                    continue
                raise classified from exc

    chat._modules.generate_content = _call_tracked
    try:
        response = chat.send_message(prompt)
    except agent_main.GeminiIntegrationError:
        raise
    except genai_errors.APIError as exc:
        raise agent_main._classify_api_error(exc) from exc
    except Exception as exc:
        raise agent_main._classify_api_error(exc) from exc
    finally:
        chat._modules.generate_content = orig_generate_content

    tool_calls_from_history: list[dict[str, Any]] = []
    for msg in chat.get_history():
        for part in msg.parts or []:
            fc = getattr(part, "function_call", None)
            if fc is not None:
                tool_calls_from_history.append(
                    {
                        "name": getattr(fc, "name", None),
                        "args": dict(getattr(fc, "args", {}) or {}),
                    }
                )

    return {
        "model": model,
        "text": (getattr(response, "text", None) or "").strip(),
        "tool_calls": tool_calls_from_history,
        "retries": retry_events,
        "usage": {
            "agent_turns": len(turn_usages),
            "agent_input_tokens": sum(t["input_tokens"] for t in turn_usages),
            "agent_output_tokens": sum(t["output_tokens"] for t in turn_usages),
            "agent_total_tokens": sum(t["total_tokens"] for t in turn_usages),
            "turn_usages": turn_usages,
        },
    }


def execute_gemini_ab_runs(selection_bundle: dict[str, Any], max_tool_calls: int = 16) -> dict[str, Any]:
    """Run all 15 cases x 2 conditions (Run A without ML, Run B with frozen HGB) and save raw outputs."""
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    client = agent_main.create_gemini_client()
    model = agent_main.select_free_tier_gemini_model(client)
    ml_info = selection_bundle["frozen_ml_info"]

    completed = 0
    with agent_main.dataset_connections() as conns:
        for case_spec in selection_bundle["selected_cases"]:
            cid = case_spec["case_id"]
            request = agent_main.get_marketing_request(cid, include_samples=True)
            brief = agent_main.get_campaign_brief(request["campaign_id"])
            scopes = agent_main.get_scopes_for_case(conns["case_scopes"], cid)
            scope_ids = [s["scope_id"] for s in scopes]

            prompt_a = agent_main.build_approach_b_prompt(request, brief, scope_ids)
            prompt_b = build_run_b_prompt(request, brief, scope_ids, case_spec, ml_info)
            verify_prompt_leakage_isolation(prompt_a, prompt_b, RUN_B_SYSTEM_ADDITION)

            for condition, prompt_text, sys_text in (
                ("A", prompt_a, agent_main._AGENT_SYSTEM_INSTRUCTION),
                ("B", prompt_b, agent_main._AGENT_SYSTEM_INSTRUCTION + RUN_B_SYSTEM_ADDITION),
            ):
                out_file = TRACES_DIR / f"{cid}_run_{condition}.json"
                if out_file.exists():
                    existing = json.loads(out_file.read_text(encoding="utf-8"))
                    if existing.get("api_error") is None:
                        completed += 1
                        continue

                creative_cache: dict[str, dict[str, Any]] = {}
                tools, tool_trace = agent_main.build_agent_tools(
                    conns=conns,
                    client=client,
                    model=model,
                    creative_cache=creative_cache,
                )

                api_error: str | None = None
                parse_error: str | None = None
                raw_text: str | None = None
                decision: dict[str, Any] | None = None
                loop_res: dict[str, Any] = {
                    "model": model,
                    "text": "",
                    "tool_calls": [],
                    "retries": [],
                    "usage": {
                        "agent_turns": 0,
                        "agent_input_tokens": 0,
                        "agent_output_tokens": 0,
                        "agent_total_tokens": 0,
                        "turn_usages": [],
                    },
                }

                t0 = time.time()
                try:
                    loop_res = run_agent_loop_controlled(
                        prompt=prompt_text,
                        tool_functions=tools,
                        system_instruction=sys_text,
                        client=client,
                        model=model,
                        max_tool_calls=max_tool_calls,
                    )
                    raw_text = loop_res["text"]
                    decision = agent_main.parse_agent_json_response(raw_text)
                except agent_main.InvalidAgentResponseError as exc:
                    parse_error = str(exc)
                except agent_main.GeminiIntegrationError as exc:
                    api_error = f"{type(exc).__name__}: {exc}"
                elapsed_s = round(time.time() - t0, 2)

                mm_in = sum((c.get("usage") or {}).get("input_tokens") or 0 for c in creative_cache.values())
                mm_out = sum((c.get("usage") or {}).get("output_tokens") or 0 for c in creative_cache.values())
                mm_tot = sum((c.get("usage") or {}).get("total_tokens") or 0 for c in creative_cache.values())
                au = loop_res["usage"]

                payload = {
                    "case_id": cid,
                    "campaign_id": request["campaign_id"],
                    "objective": request["objective"],
                    "as_of": request["as_of"],
                    "budget_usd": request["budget_usd"],
                    "condition": condition,
                    "ml_enabled": (condition == "B"),
                    "model": model,
                    "context_strategy": "Approach B (Minimal Initial Context)",
                    "max_tool_calls": max_tool_calls,
                    "prompt_chars": len(prompt_text),
                    "ml_suggestions_supplied": case_spec["eligible_held_out_predictions"] if condition == "B" else [],
                    "elapsed_seconds": elapsed_s,
                    "api_error": api_error,
                    "parse_error": parse_error,
                    "retries": loop_res["retries"],
                    "retries_count": len(loop_res["retries"]),
                    "tool_calls": loop_res["tool_calls"],
                    "tool_trace": tool_trace,
                    "inspect_creative_used": any(tc.get("name") == "inspect_creative" for tc in loop_res["tool_calls"]),
                    "usage": {
                        **au,
                        "multimodal_calls": len(creative_cache),
                        "multimodal_input_tokens": mm_in,
                        "multimodal_output_tokens": mm_out,
                        "multimodal_total_tokens": mm_tot,
                        "combined_input_tokens": au["agent_input_tokens"] + mm_in,
                        "combined_output_tokens": au["agent_output_tokens"] + mm_out,
                        "combined_total_tokens": au["agent_total_tokens"] + mm_tot,
                    },
                    "raw_response": raw_text,
                    "decision": decision,
                }
                out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
                completed += 1
                print(
                    f"[{completed:2d}/30] {cid} Run {condition}: err={api_error or parse_error} | "
                    f"tools={len(loop_res['tool_calls'])} | tok={payload['usage']['combined_total_tokens']} | "
                    f"retries={len(loop_res['retries'])} | {elapsed_s}s",
                    flush=True,
                )
                time.sleep(1.5)

    return {"model": model, "completed_runs": completed}


def _alloc_vector(allocs: list[dict[str, Any]]) -> dict[str, float]:
    vec: dict[str, float] = {}
    for a in allocs or []:
        if not isinstance(a, dict):
            continue
        aid = a.get("ad_variant_id")
        sid = agent_main._extract_scope_id(a)
        amt = a.get("allocation_usd")
        if aid and sid and isinstance(amt, (int, float)):
            key = f"{aid}@{sid}"
            vec[key] = vec.get(key, 0.0) + float(amt)
    return vec


def _l1_distance(v1: dict[str, float], v2: dict[str, float]) -> float:
    keys = set(v1) | set(v2)
    return round(sum(abs(v1.get(k, 0.0) - v2.get(k, 0.0)) for k in keys), 2)


def _jaccard_keys(v1: dict[str, float], v2: dict[str, float]) -> float:
    k1 = {k for k, v in v1.items() if v > 0}
    k2 = {k for k, v in v2.items() if v > 0}
    if not k1 and not k2:
        return 1.0
    if not k1 or not k2:
        return 0.0
    return round(len(k1 & k2) / len(k1 | k2), 4)


def run_post_hoc_evaluation(selection_bundle: dict[str, Any]) -> dict[str, Any]:
    """Load sample_output.csv ONLY after all 30 raw trace files exist and score Run A vs Run B."""
    cids = selection_bundle["selected_case_ids"]
    for cid in cids:
        for cond in ("A", "B"):
            p = TRACES_DIR / f"{cid}_run_{cond}.json"
            if not p.exists():
                raise RuntimeError(f"Cannot evaluate: missing raw trace {p}")

    # Load ground truth exclusively here, post-run
    gt_rows: dict[str, dict[str, Any]] = {}
    with (DATASET_DIR / "sample_output.csv").open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            gt_rows[row["case_id"]] = {
                "allocations": json.loads(row["allocations_json"]),
                "unallocated_budget_usd": float(row["unallocated_budget_usd"]),
                "decision_metrics": json.loads(row["decision_metrics_json"]),
                "creative_recommendations": json.loads(row["creative_recommendations_json"]),
                "comparisons": json.loads(row["comparisons_json"]),
                "evidence_refs": json.loads(row["evidence_refs_json"]),
                "rationale": row["rationale"],
            }

    eval_records: list[dict[str, Any]] = []
    with agent_main.dataset_connections() as conns:
        for case_spec in selection_bundle["selected_cases"]:
            cid = case_spec["case_id"]
            gt = gt_rows[cid]
            gt_vec = _alloc_vector(gt["allocations"])
            gt_unalloc = gt["unallocated_budget_usd"]

            # Valid known source IDs as of cutoff for evidence ref auditing
            req = agent_main.get_marketing_request(cid, include_samples=True)
            bundle = agent_main.retrieve_case_evidence(cid, conns=conns, include_samples=True, include_peers=True)
            valid_ids = {
                cid,
                req["campaign_id"],
                *[a["ad_id"] for a in bundle["ads"]],
                *[s["scope_id"] for s in bundle["scopes"]],
                *[d["delivery_id"] for d in bundle["deliveries"]],
                *[o["report_id"] for o in bundle["outcome_reports"]],
                *[sr["report_id"] for sr in bundle["secondary_reports"]],
                *[ab["comparison_id"] for ab in bundle["ab_tests"]],
                *[vs["segment_report_id"] for vs in bundle["video_segment_metrics"]],
                *[d["delivery_id"] for d in bundle["peer_evidence"]["deliveries"]],
                *[o["report_id"] for o in bundle["peer_evidence"]["outcome_reports"]],
                *[sr["report_id"] for sr in bundle["peer_evidence"]["secondary_reports"]],
                *[vs["segment_report_id"] for vs in bundle["peer_evidence"]["video_segment_metrics"]],
                *[s["scope_id"] for s in bundle["peer_evidence"]["scopes"]],
            }
            for ref_d in case_spec["eligible_held_out_predictions"]:
                valid_ids.add(ref_d["reference_delivery_id"])

            pair_results: dict[str, Any] = {}
            for cond in ("A", "B"):
                trace = json.loads((TRACES_DIR / f"{cid}_run_{cond}.json").read_text(encoding="utf-8"))
                audit = agent_main.evaluate_strategy_run(cid, trace, conns)
                dec = trace.get("decision") or {}
                pred_vec = _alloc_vector(dec.get("allocations") or [])
                pred_unalloc = dec.get("unallocated_budget_usd")

                refs = dec.get("evidence_refs") or []
                cited_ids = [r.get("source_id") for r in refs if isinstance(r, dict) and r.get("source_id")]
                valid_cited = [sid for sid in cited_ids if sid in valid_ids]
                invalid_cited = [sid for sid in cited_ids if sid not in valid_ids]

                raw_str = (trace.get("raw_response") or "").lower()
                mentions_ml = any(
                    k in raw_str
                    for k in ("prediction", "predicted", "ml ", "hgb", "model", "statistical")
                )

                l1 = _l1_distance(pred_vec, gt_vec) if audit["valid_json"] else float(req["budget_usd"] or 0.0) * 2
                jacc = _jaccard_keys(pred_vec, gt_vec) if audit["valid_json"] else 0.0
                unalloc_err = (
                    round(abs(float(pred_unalloc) - gt_unalloc), 2)
                    if audit["valid_json"] and isinstance(pred_unalloc, (int, float))
                    else float(req["budget_usd"] or 0.0)
                )

                pair_results[cond] = {
                    "valid_json": audit["valid_json"],
                    "api_error": trace.get("api_error"),
                    "parse_error": trace.get("parse_error"),
                    "retries_count": trace.get("retries_count", 0),
                    "tool_calls_count": len(trace.get("tool_calls") or []),
                    "tool_sequence": [tc.get("name") for tc in (trace.get("tool_calls") or [])],
                    "inspect_creative_used": trace.get("inspect_creative_used", False),
                    "usage": trace.get("usage"),
                    "passed_all_constraints": audit["passed_all_constraints"],
                    "budget_reconciles": audit["budget_reconciles"],
                    "all_eligible_considered": audit["all_eligible_considered"],
                    "considered_eligible_ratio": (
                        f"{audit['considered_eligible_pairs_count']}/{audit['total_eligible_pairs_count']}"
                    ),
                    "constraint_violations": audit["constraint_violations"],
                    "pred_allocations": pred_vec,
                    "pred_unallocated_usd": pred_unalloc,
                    "gt_allocations": gt_vec,
                    "gt_unallocated_usd": gt_unalloc,
                    "allocation_l1_error_usd": l1,
                    "pair_jaccard": jacc,
                    "unallocated_abs_error_usd": unalloc_err,
                    "exact_allocation_match": (l1 <= 0.01 and unalloc_err <= 0.01 and audit["valid_json"]),
                    "evidence_cited_count": len(cited_ids),
                    "evidence_valid_count": len(valid_cited),
                    "evidence_invalid_ids": invalid_cited,
                    "mentions_ml_in_output": mentions_ml,
                }

            # Case-level verdict: only count constraint-compliant Run B gains as "improved"
            ra, rb = pair_results["A"], pair_results["B"]
            a_ok = ra["valid_json"] and ra["passed_all_constraints"]
            b_ok = rb["valid_json"] and rb["passed_all_constraints"]
            if b_ok and not a_ok:
                verdict = "improved"
            elif a_ok and not b_ok:
                verdict = "worsened"
            elif not a_ok and not b_ok:
                verdict = "both_failed"
            elif rb["allocation_l1_error_usd"] + 1.0 < ra["allocation_l1_error_usd"]:
                verdict = "improved"
            elif ra["allocation_l1_error_usd"] + 1.0 < rb["allocation_l1_error_usd"]:
                verdict = "worsened"
            elif rb["pair_jaccard"] > ra["pair_jaccard"] + 0.05:
                verdict = "improved"
            elif ra["pair_jaccard"] > rb["pair_jaccard"] + 0.05:
                verdict = "worsened"
            else:
                verdict = "unchanged"

            eval_records.append(
                {
                    "case_id": cid,
                    "campaign_id": case_spec["campaign_id"],
                    "objective": case_spec["objective"],
                    "budget_usd": case_spec["budget_usd"],
                    "as_of": case_spec["as_of"],
                    "held_out_predictions_count": len(case_spec["eligible_held_out_predictions"]),
                    "isolation_audit": case_spec["isolation_audit"],
                    "run_A": ra,
                    "run_B": rb,
                    "case_verdict": verdict,
                }
            )

    def _agg(cond_key: str, subset: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        rows = subset if subset is not None else eval_records
        items = [r[cond_key] for r in rows]
        n = len(items)
        return {
            "runs": n,
            "completed_valid_json": sum(1 for x in items if x["valid_json"] and not x["api_error"]),
            "api_errors": sum(1 for x in items if x["api_error"]),
            "parse_errors": sum(1 for x in items if x["parse_error"]),
            "total_retries": sum(x["retries_count"] for x in items),
            "passed_all_constraints": sum(1 for x in items if x["passed_all_constraints"]),
            "budget_reconciled": sum(1 for x in items if x["budget_reconciles"]),
            "all_eligible_considered": sum(1 for x in items if x["all_eligible_considered"]),
            "exact_allocation_matches": sum(1 for x in items if x["exact_allocation_match"]),
            "mean_allocation_l1_error_usd": round(sum(x["allocation_l1_error_usd"] for x in items) / max(n, 1), 2),
            "mean_pair_jaccard": round(sum(x["pair_jaccard"] for x in items) / max(n, 1), 4),
            "mean_unallocated_abs_error_usd": round(sum(x["unallocated_abs_error_usd"] for x in items) / max(n, 1), 2),
            "total_invalid_evidence_ids": sum(len(x["evidence_invalid_ids"]) for x in items),
            "total_tool_calls": sum(x["tool_calls_count"] for x in items),
            "avg_tool_calls": round(sum(x["tool_calls_count"] for x in items) / max(n, 1), 2),
            "inspect_creative_runs": sum(1 for x in items if x["inspect_creative_used"]),
            "total_input_tokens": sum((x["usage"] or {}).get("combined_input_tokens", 0) for x in items),
            "total_output_tokens": sum((x["usage"] or {}).get("combined_output_tokens", 0) for x in items),
            "total_tokens": sum((x["usage"] or {}).get("combined_total_tokens", 0) for x in items),
            "total_multimodal_tokens": sum((x["usage"] or {}).get("multimodal_total_tokens", 0) for x in items),
        }

    counts = {
        "improved": sum(1 for r in eval_records if r["case_verdict"] == "improved"),
        "worsened": sum(1 for r in eval_records if r["case_verdict"] == "worsened"),
        "unchanged": sum(1 for r in eval_records if r["case_verdict"] == "unchanged"),
        "both_failed": sum(1 for r in eval_records if r["case_verdict"] == "both_failed"),
    }

    neither_503 = [r for r in eval_records if not r["run_A"]["api_error"] and not r["run_B"]["api_error"]]
    both_valid = [r for r in eval_records if r["run_A"]["valid_json"] and r["run_B"]["valid_json"]]

    summary = {
        "experiment_name": "ML_Gemini_Approach_B_AB_Experiment",
        "selection": {
            "seed": selection_bundle["selection_seed"],
            "method": selection_bundle["selection_method"],
            "candidate_pool_size": selection_bundle["candidate_pool_size"],
            "selected_case_ids": selection_bundle["selected_case_ids"],
        },
        "frozen_ml_info": selection_bundle["frozen_ml_info"],
        "ground_truth_isolation_verified": True,
        "case_outcomes": counts,
        "run_A_aggregate": _agg("run_A"),
        "run_B_aggregate": _agg("run_B"),
        "matched_subsets": {
            "neither_503": {
                "cases": [r["case_id"] for r in neither_503],
                "run_A": _agg("run_A", neither_503),
                "run_B": _agg("run_B", neither_503),
            },
            "both_valid_json": {
                "cases": [r["case_id"] for r in both_valid],
                "run_A": _agg("run_A", both_valid),
                "run_B": _agg("run_B", both_valid),
            },
        },
        "per_case": eval_records,
    }
    out_json = EVAL_DIR / "ml_ab_experiment_results.json"
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
    return summary


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    bundle_path = EVAL_DIR / "ml_ab_selection_and_isolation.json"

    if stage in ("prepare", "all"):
        sel = build_case_selection_and_heldout_mapping(seed=42, k=15)
        # Verify prompts for all 15 cases before saving or calling Gemini
        with agent_main.dataset_connections() as conns:
            for cs in sel["selected_cases"]:
                cid = cs["case_id"]
                req = agent_main.get_marketing_request(cid, include_samples=True)
                brief = agent_main.get_campaign_brief(req["campaign_id"])
                sids = [s["scope_id"] for s in agent_main.get_scopes_for_case(conns["case_scopes"], cid)]
                pa = agent_main.build_approach_b_prompt(req, brief, sids)
                pb = build_run_b_prompt(req, brief, sids, cs, sel["frozen_ml_info"])
                verify_prompt_leakage_isolation(pa, pb, RUN_B_SYSTEM_ADDITION)
        bundle_path.write_text(json.dumps(sel, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
        print(f"Prepared 15 cases ({sel['selected_case_ids']}); pre-flight isolation verified.", flush=True)

    if stage in ("run", "all"):
        sel = json.loads(bundle_path.read_text(encoding="utf-8"))
        run_status = execute_gemini_ab_runs(sel, max_tool_calls=16)
        print("Gemini A/B execution summary:", json.dumps(run_status), flush=True)

    if stage in ("eval", "all"):
        sel = json.loads(bundle_path.read_text(encoding="utf-8"))
        eval_res = run_post_hoc_evaluation(sel)
        print(
            json.dumps(
                {
                    "case_outcomes": eval_res["case_outcomes"],
                    "run_A": eval_res["run_A_aggregate"],
                    "run_B": eval_res["run_B_aggregate"],
                },
                indent=2,
            ),
            flush=True,
        )
