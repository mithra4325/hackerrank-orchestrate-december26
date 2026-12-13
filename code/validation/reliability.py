"""Reliability wrapper: session-preserving regeneration, tool budget tracking, retries & fallback."""

from __future__ import annotations

from dataclasses import dataclass, field
import functools
import hashlib
import inspect
from pathlib import Path
import sqlite3
import sys
from typing import Any, Callable, Optional, Sequence, get_type_hints

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import main as agent_main  # noqa: E402
from .ground_truth import CaseVerificationContext, build_case_verification_context  # noqa: E402
from .validators import ValidationReport, validate_agent_decision  # noqa: E402

DEFAULT_FALLBACK_MODELS: tuple[str, ...] = (
    "models/gemini-3.5-flash-lite",
    "models/gemini-3.1-flash-lite",
    "models/gemini-3.6-flash",
    "models/gemini-3.5-flash",
)


@dataclass
class ToolBudgetState:
    """Tracks tool calls across an entire multi-turn / regeneration session."""

    limit: int
    used: int = 0
    history: list[dict[str, Any]] = field(default_factory=list)

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)


def build_tool_budget_aware_tools(
    base_tools: Sequence[Callable[..., Any]],
    budget: ToolBudgetState,
) -> list[Callable[..., Any]]:
    """Wrap existing agent tools cleanly to enforce tool limits and report remaining budget per call."""
    wrapped: list[Callable[..., Any]] = []

    for fn in base_tools:
        def _make_wrapper(orig_fn: Callable[..., Any]) -> Callable[..., Any]:
            @functools.wraps(orig_fn)
            def _wrapped(*args: Any, **kwargs: Any) -> Any:
                if budget.remaining <= 0:
                    budget.history.append(
                        {"tool": orig_fn.__name__, "blocked": True, "remaining": 0}
                    )
                    return {
                        "error": f"Tool-call limit reached ({budget.limit}/{budget.limit} used). Proceed with available evidence.",
                        "_tool_budget": {
                            "used": budget.used,
                            "remaining": 0,
                            "limit": budget.limit,
                        },
                    }
                budget.used += 1
                res = orig_fn(*args, **kwargs)
                budget.history.append(
                    {"tool": orig_fn.__name__, "blocked": False, "used": budget.used, "remaining": budget.remaining}
                )
                if isinstance(res, dict):
                    res_copy = dict(res)
                    res_copy["_tool_budget"] = {
                        "used": budget.used,
                        "remaining": budget.remaining,
                        "limit": budget.limit,
                    }
                    return res_copy
                return res

            # Resolve real evaluated annotations so google-genai schema builder works cleanly
            try:
                _wrapped.__annotations__ = get_type_hints(orig_fn)
            except Exception:
                _wrapped.__annotations__ = dict(getattr(orig_fn, "__annotations__", {}))
            _wrapped.__signature__ = inspect.signature(orig_fn)  # type: ignore[attr-defined]
            return _wrapped

        wrapped.append(_make_wrapper(fn))
    return wrapped


def _resolve_model_chain(
    client: Any,
    primary_model: str | None = None,
    fallback_models: Sequence[str] | None = None,
) -> list[str]:
    """Build ordered bounded list of primary + available fallback models."""
    available: list[str] = []
    try:
        available = agent_main.list_available_gemini_models(client)
    except Exception:
        available = []

    chain: list[str] = []
    if primary_model:
        chain.append(primary_model)
    else:
        try:
            chain.append(agent_main.select_free_tier_gemini_model(client))
        except Exception:
            chain.append(DEFAULT_FALLBACK_MODELS[0])

    candidates = list(fallback_models) if fallback_models is not None else list(DEFAULT_FALLBACK_MODELS)
    if available:
        avail_set = set(available)
        for m in candidates:
            if m in avail_set and m not in chain:
                chain.append(m)
        if fallback_models is None:
            for m in available:
                if "flash" in m.lower() and m not in chain:
                    chain.append(m)
    else:
        for m in candidates:
            if m not in chain:
                chain.append(m)
    return chain


def run_validated_agent(
    case_id: str,
    context_strategy: str = "A",
    client: Any = None,
    primary_model: str | None = None,
    fallback_models: Sequence[str] | None = None,
    max_tool_calls: int = 16,
    max_api_retries: int = 2,
    max_regenerations: int = 2,
    retry_delay_seconds: float | None = None,
    allow_auto_correct_capacity: bool = True,
    include_samples: bool = True,
    conns: dict[str, sqlite3.Connection] | None = None,
    prior_execution_note: str | None = None,
) -> dict[str, Any]:
    """Run Gemini agent with session-preserving validation feedback, retries, and fallback.

    Preserves Gemini as the allocation decision-maker while strictly verifying every response
    against the independent CaseVerificationContext.
    """
    if client is not None:
        active_client = client
    else:
        api_key = agent_main.load_gemini_api_key()
        active_client = genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=60000),
        )
    model_chain = _resolve_model_chain(active_client, primary_model=primary_model, fallback_models=fallback_models)

    def _run_with_conns(active_conns: dict[str, sqlite3.Connection]) -> dict[str, Any]:
        req = agent_main.parse_and_validate_request(case_id, include_samples=include_samples)
        resolved_case_id = req["case_id"]
        ctx: CaseVerificationContext = build_case_verification_context(
            resolved_case_id, conns=active_conns, include_samples=include_samples
        )
        brief = agent_main.get_campaign_brief(req["campaign_id"])
        scopes = agent_main.get_scopes_for_case(active_conns["case_scopes"], resolved_case_id)
        scope_ids = [s["scope_id"] for s in scopes]

        norm_strat = context_strategy.strip().upper()
        if norm_strat == "A":
            bundle = agent_main.retrieve_case_evidence(
                resolved_case_id, conns=active_conns, include_samples=include_samples, include_peers=True
            )
            base_prompt = agent_main.build_approach_a_prompt(bundle)
        elif norm_strat == "B":
            base_prompt = agent_main.build_approach_b_prompt(req, brief, scope_ids)
        else:
            raise ValueError(f"Unsupported context_strategy: {context_strategy!r}")

        initial_prompt = (
            base_prompt
            + (f"\n\n{prior_execution_note.strip()}" if prior_execution_note and prior_execution_note.strip() else "")
            + f"\n\nSESSION TOOL-CALL BUDGET: Maximum {max_tool_calls} total tool calls across this session "
            "(after each tool call and turn, remaining tool calls are reported)."
        )
        all_turn_usages: list[dict[str, int]] = []
        all_mm_cache: dict[str, dict[str, Any]] = {}
        last_tool_trace: list[dict[str, Any]] = []
        last_budget: ToolBudgetState | None = None

        recovery_log: dict[str, Any] = {
            "case_id": resolved_case_id,
            "context_strategy": norm_strat,
            "system_instruction_sha256": hashlib.sha256(
                agent_main._AGENT_SYSTEM_INSTRUCTION.encode("utf-8")
            ).hexdigest(),
            "in_memory_session_active": False,
            "models_attempted": [],
            "model_switches": [],
            "api_retries": [],
            "regeneration_attempts": 0,
            "validation_history": [],
            "session_messages": [],
            "raw_responses": [],
            "last_errors": [],
        }

        for model_idx, model_name in enumerate(model_chain):
            if model_idx > 0:
                recovery_log["model_switches"].append(
                    {
                        "from_model": model_chain[model_idx - 1],
                        "to_model": model_name,
                        "reason": recovery_log["last_errors"][-1] if recovery_log["last_errors"] else "previous_model_failed",
                    }
                )
            recovery_log["models_attempted"].append(model_name)

            creative_cache: dict[str, dict[str, Any]] = {}
            base_tools, tool_trace = agent_main.build_agent_tools(
                conns=active_conns,
                client=active_client,
                model=model_name,
                creative_cache=creative_cache,
            )
            budget = ToolBudgetState(limit=max_tool_calls)
            tracked_tools = build_tool_budget_aware_tools(base_tools, budget)
            last_tool_trace = tool_trace
            last_budget = budget

            session_chat: Any = None
            turn_usages: list[dict[str, int]] = []
            current_message = initial_prompt
            model_failed_api = False

            for regen_round in range(max_regenerations + 1):
                recovery_log["session_messages"].append(
                    {
                        "role": "user",
                        "model": model_name,
                        "round": regen_round,
                        "remaining_tool_calls_before": budget.remaining,
                        "message_preview": current_message[:250],
                        "regeneration_instruction": current_message if regen_round > 0 else None,
                    }
                )
                try:
                    loop_res = agent_main.run_agent_loop(
                        prompt=current_message,
                        tool_functions=tracked_tools,
                        client=active_client,
                        model=model_name,
                        max_tool_calls=budget.remaining,
                        response_mime_type="application/json",
                        chat=session_chat,
                        system_instruction=agent_main._AGENT_SYSTEM_INSTRUCTION,
                        max_api_retries=max_api_retries,
                        retry_delay_seconds=retry_delay_seconds,
                        return_chat=True,
                        api_retries_out=recovery_log["api_retries"],
                    )
                except agent_main.GeminiIntegrationError as exc:
                    recovery_log["last_errors"].append(f"API failure ({model_name}): {exc}")
                    model_failed_api = True
                    break
                except (genai_errors.APIError, Exception) as exc:
                    classified = agent_main._classify_api_error(exc)
                    recovery_log["last_errors"].append(f"API failure ({model_name}): {classified}")
                    model_failed_api = True
                    break

                session_chat = loop_res["chat"]
                round_turns = loop_res["usage"].get("turn_usages") or []
                turn_usages.extend(round_turns)
                all_turn_usages.extend(round_turns)
                all_mm_cache.update(creative_cache)
                raw_text = loop_res["text"]
                recovery_log["raw_responses"].append(
                    {
                        "model": model_name,
                        "round": regen_round,
                        "raw_text": raw_text,
                    }
                )
                recovery_log["session_messages"].append(
                    {
                        "role": "model",
                        "model": model_name,
                        "round": regen_round,
                        "remaining_tool_calls_after": budget.remaining,
                        "raw_text_preview": raw_text[:250],
                    }
                )

                # Step A: Parse JSON
                try:
                    parsed = agent_main.parse_agent_json_response(raw_text)
                except agent_main.InvalidAgentResponseError as exc:
                    err_msg = f"Response parse/schema error: {exc}"
                    recovery_log["validation_history"].append(
                        {
                            "model": model_name,
                            "round": regen_round,
                            "valid": False,
                            "errors": [err_msg],
                            "auto_corrections": [],
                        }
                    )
                    recovery_log["last_errors"].append(err_msg)
                    if regen_round < max_regenerations:
                        recovery_log["regeneration_attempts"] += 1
                        current_message = (
                            f"VALIDATION FAILED: {err_msg}\n"
                            f"Remaining tool calls in this session: {budget.remaining}.\n"
                            "Regenerate the ENTIRE valid JSON object matching `required_json_schema`."
                        )
                        continue
                    break

                # Step B: Complete independent multi-layer validation
                report: ValidationReport = validate_agent_decision(
                    parsed,
                    ctx=ctx,
                    allow_auto_correct=allow_auto_correct_capacity,
                )
                recovery_log["validation_history"].append(
                    {
                        "model": model_name,
                        "round": regen_round,
                        "valid": report.valid,
                        "errors": report.all_errors,
                        "warnings": report.warnings,
                        "auto_corrections": report.auto_corrections,
                        "material_change_required": report.material_change_required,
                    }
                )

                if report.valid and report.normalized_decision is not None:
                    mm_in = sum((c.get("usage") or {}).get("input_tokens") or 0 for c in creative_cache.values())
                    mm_out = sum((c.get("usage") or {}).get("output_tokens") or 0 for c in creative_cache.values())
                    mm_tot = sum((c.get("usage") or {}).get("total_tokens") or 0 for c in creative_cache.values())
                    a_in = sum(u["input_tokens"] for u in turn_usages)
                    a_out = sum(u["output_tokens"] for u in turn_usages)
                    a_tot = sum(u["total_tokens"] for u in turn_usages)
                    return {
                        "status": "passed",
                        "case_id": resolved_case_id,
                        "normalized_request": req,
                        "model": model_name,
                        "context_strategy": norm_strat,
                        "initial_response": (
                            recovery_log["raw_responses"][0]["raw_text"]
                            if recovery_log["raw_responses"]
                            else raw_text
                        ),
                        "decision": report.normalized_decision,
                        "raw_text": raw_text,
                        "validation_report": {
                            "valid": True,
                            "warnings": report.warnings,
                            "auto_corrections": report.auto_corrections,
                        },
                        "tool_budget": {
                            "limit": budget.limit,
                            "used": budget.used,
                            "remaining": budget.remaining,
                        },
                        "tool_trace": tool_trace,
                        "usage": {
                            "agent_turns": len(turn_usages),
                            "agent_input_tokens": a_in,
                            "agent_output_tokens": a_out,
                            "agent_total_tokens": a_tot,
                            "multimodal_calls": len(creative_cache),
                            "multimodal_total_tokens": mm_tot,
                            "combined_input_tokens": a_in + mm_in,
                            "combined_output_tokens": a_out + mm_out,
                            "combined_total_tokens": a_tot + mm_tot,
                        },
                        "recovery": recovery_log,
                    }

                # Validation failed -> preserve session history and request complete regeneration
                recovery_log["last_errors"].append("; ".join(report.all_errors))
                if regen_round < max_regenerations:
                    recovery_log["regeneration_attempts"] += 1
                    current_message = report.build_regeneration_feedback(budget.remaining)
                    continue
                break

            if model_failed_api:
                continue
            # Exhausted regenerations on current model; try next fallback model if available
            continue

        # All permitted recovery attempts & fallback models exhausted -> safe failure without fabrication
        f_mm_in = sum((c.get("usage") or {}).get("input_tokens") or 0 for c in all_mm_cache.values())
        f_mm_out = sum((c.get("usage") or {}).get("output_tokens") or 0 for c in all_mm_cache.values())
        f_mm_tot = sum((c.get("usage") or {}).get("total_tokens") or 0 for c in all_mm_cache.values())
        f_in = sum(u["input_tokens"] for u in all_turn_usages)
        f_out = sum(u["output_tokens"] for u in all_turn_usages)
        f_tot = sum(u["total_tokens"] for u in all_turn_usages)
        return {
            "status": "failed",
            "case_id": resolved_case_id,
            "normalized_request": req,
            "model": model_chain[-1] if model_chain else None,
            "context_strategy": norm_strat,
            "initial_response": (
                recovery_log["raw_responses"][0]["raw_text"]
                if recovery_log["raw_responses"]
                else None
            ),
            "decision": None,
            "raw_text": (
                recovery_log["raw_responses"][-1]["raw_text"]
                if recovery_log["raw_responses"]
                else None
            ),
            "tool_budget": (
                {
                    "limit": last_budget.limit,
                    "used": last_budget.used,
                    "remaining": last_budget.remaining,
                }
                if last_budget is not None
                else {"limit": max_tool_calls, "used": 0, "remaining": max_tool_calls}
            ),
            "tool_trace": last_tool_trace,
            "usage": {
                "agent_turns": len(all_turn_usages),
                "agent_input_tokens": f_in,
                "agent_output_tokens": f_out,
                "agent_total_tokens": f_tot,
                "multimodal_calls": len(all_mm_cache),
                "multimodal_total_tokens": f_mm_tot,
                "combined_input_tokens": f_in + f_mm_in,
                "combined_output_tokens": f_out + f_mm_out,
                "combined_total_tokens": f_tot + f_mm_tot,
            },
            "evidence_unavailable": not ctx.has_any_valid_evidence,
            "error": recovery_log["last_errors"][-1] if recovery_log["last_errors"] else "All recovery attempts exhausted.",
            "recovery": recovery_log,
        }

    if conns is not None:
        return _run_with_conns(conns)
    with agent_main.dataset_connections() as managed:
        return _run_with_conns(managed)
