"""Independent validators, unambiguous normalizer/capacity adjuster, and feedback generator."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
import json
import re
from typing import Any

from .ground_truth import CaseVerificationContext

BUDGET_TOLERANCE_USD = 1e-6

PERMITTED_METRIC_STATUSES = {
    "confirmed",
    "pending",
    "unavailable",
    "partial_window",
    "projected",
}
PERMITTED_COMPARISON_STATUSES = {"analyzed", "proposed"}
PERMITTED_OPERATORS = {"<=", ">="}

REQUIRED_TOP_LEVEL_KEYS = (
    "case_id",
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

# Ambiguous capacity trim larger than this share/amount is treated as a material strategic change -> Gemini regeneration.
MAX_NONMATERIAL_TRIM_FRACTION = 0.15
MAX_NONMATERIAL_TRIM_USD = 10.0


@dataclass
class ValidationReport:
    """Structured outcome from the complete multi-layer validation pipeline."""

    valid: bool
    schema_errors: list[str] = field(default_factory=list)
    budget_errors: list[str] = field(default_factory=list)
    eligibility_errors: list[str] = field(default_factory=list)
    capacity_errors: list[str] = field(default_factory=list)
    secondary_errors: list[str] = field(default_factory=list)
    objective_errors: list[str] = field(default_factory=list)
    evidence_errors: list[str] = field(default_factory=list)
    semantic_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    auto_corrections: list[str] = field(default_factory=list)
    material_change_required: bool = False
    normalized_decision: dict[str, Any] | None = None

    @property
    def all_errors(self) -> list[str]:
        return [
            *self.schema_errors,
            *self.budget_errors,
            *self.eligibility_errors,
            *self.capacity_errors,
            *self.secondary_errors,
            *self.objective_errors,
            *self.evidence_errors,
            *self.semantic_errors,
        ]

    def build_regeneration_feedback(self, remaining_tool_calls: int) -> str:
        """Build actionable session feedback requiring complete JSON regeneration."""
        lines = [
            "VALIDATION FAILED. Your previous allocation decision violated one or more required rules.",
            f"Remaining tool calls in this session: {remaining_tool_calls}.",
            "",
            "Errors detected:",
        ]
        for idx, err in enumerate(self.all_errors, start=1):
            lines.append(f"{idx}. {err}")
        if self.material_change_required:
            lines.append(
                "Note: Correcting capacity violations would materially change your budget strategy; "
                "re-evaluate all eligible alternatives rather than trimming blindly."
            )
        lines.extend(
            [
                "",
                "Please regenerate the ENTIRE valid JSON object from scratch (do NOT return a partial patch).",
                "Ensure sum(allocations.allocation_usd) + unallocated_budget_usd == budget_usd within $0.000001, "
                "respect every eligibility, spend-cap, remaining-capacity, and confirmed secondary-metric constraint as of `as_of`, "
                "and cite only existing, non-future source_ids.",
            ]
        )
        return "\n".join(lines)


def _extract_scope_id(obj: dict[str, Any]) -> str | None:
    sc = obj.get("scope")
    if isinstance(sc, dict) and isinstance(sc.get("scope_id"), str):
        return sc["scope_id"].strip()
    if isinstance(obj.get("scope_id"), str):
        return obj["scope_id"].strip()
    return None


def _is_real_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def normalize_decision_payload(raw_decision: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Apply ONLY unambiguous formatting normalizations without inventing or mutating values."""
    d = copy.deepcopy(raw_decision)
    notes: list[str] = []

    if isinstance(d.get("case_id"), str):
        d["case_id"] = d["case_id"].strip()
    if isinstance(d.get("rationale"), str):
        stripped = d["rationale"].strip()
        if stripped != d["rationale"]:
            d["rationale"] = stripped
            notes.append("Trimmed surrounding whitespace on `rationale`.")

    # Normalise allocations[i]: promote flat `scope_id` -> `{"scope_id": ...}` when `scope` absent
    if isinstance(d.get("allocations"), list):
        norm_allocs = []
        for idx, item in enumerate(d["allocations"]):
            if not isinstance(item, dict):
                norm_allocs.append(item)
                continue
            item_c = copy.deepcopy(item)
            if isinstance(item_c.get("ad_variant_id"), str):
                item_c["ad_variant_id"] = item_c["ad_variant_id"].strip()
            if "scope" not in item_c and isinstance(item_c.get("scope_id"), str):
                item_c["scope"] = {"scope_id": item_c.pop("scope_id").strip()}
                notes.append(f"Normalized `allocations[{idx}].scope_id` to `scope.scope_id`.")
            elif isinstance(item_c.get("scope"), dict) and isinstance(item_c["scope"].get("scope_id"), str):
                item_c["scope"]["scope_id"] = item_c["scope"]["scope_id"].strip()
            norm_allocs.append(item_c)
        d["allocations"] = norm_allocs

    # Normalise decision_metrics[i] scope formatting symmetrically
    if isinstance(d.get("decision_metrics"), list):
        norm_dm = []
        for idx, item in enumerate(d["decision_metrics"]):
            if not isinstance(item, dict):
                norm_dm.append(item)
                continue
            item_c = copy.deepcopy(item)
            if isinstance(item_c.get("ad_variant_id"), str):
                item_c["ad_variant_id"] = item_c["ad_variant_id"].strip()
            if "scope" not in item_c and isinstance(item_c.get("scope_id"), str):
                item_c["scope"] = {"scope_id": item_c.pop("scope_id").strip()}
                notes.append(f"Normalized `decision_metrics[{idx}].scope_id` to `scope.scope_id`.")
            elif isinstance(item_c.get("scope"), dict) and isinstance(item_c["scope"].get("scope_id"), str):
                item_c["scope"]["scope_id"] = item_c["scope"]["scope_id"].strip()
            norm_dm.append(item_c)
        d["decision_metrics"] = norm_dm

    return d, notes


def validate_schema(decision: dict[str, Any], expected_case_id: str | None = None) -> list[str]:
    """Validate required fields, nested structures, types, and permitted enum values."""
    errors: list[str] = []
    if not isinstance(decision, dict):
        return ["Response root must be a JSON object."]

    missing = False
    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in decision:
            errors.append(f"Missing required top-level field: `{key}`.")
            missing = True

    if "case_id" in decision:
        if not isinstance(decision["case_id"], str) or not decision["case_id"].strip():
            errors.append("`case_id` must be a non-empty string.")
        elif expected_case_id and decision["case_id"].strip() != expected_case_id:
            errors.append(f"`case_id` mismatch: expected `{expected_case_id}`, got `{decision['case_id']}`.")

    if "objective_interpretation" in decision:
        oi = decision["objective_interpretation"]
        if not isinstance(oi, dict):
            errors.append("`objective_interpretation` must be an object.")
        else:
            for req_k in ("primary_objective", "success_event", "secondary_constraint", "as_of"):
                if not isinstance(oi.get(req_k), str) or not oi[req_k].strip():
                    errors.append(f"`objective_interpretation.{req_k}` must be a non-empty string.")
            if not _is_real_number(oi.get("budget_usd")) or float(oi["budget_usd"]) < 0:
                errors.append("`objective_interpretation.budget_usd` must be a non-negative number.")

    if "unallocated_budget_usd" in decision:
        if not _is_real_number(decision["unallocated_budget_usd"]) or float(decision["unallocated_budget_usd"]) < -BUDGET_TOLERANCE_USD:
            errors.append("`unallocated_budget_usd` must be a non-negative number.")

    if "rationale" in decision:
        if not isinstance(decision["rationale"], str) or not decision["rationale"].strip():
            errors.append("`rationale` must be a non-empty string.")

    # allocations
    if "allocations" in decision:
        allocs = decision["allocations"]
        if not isinstance(allocs, list):
            errors.append("`allocations` must be an array.")
        else:
            for idx, item in enumerate(allocs):
                if not isinstance(item, dict):
                    errors.append(f"`allocations[{idx}]` must be an object.")
                    continue
                if not isinstance(item.get("ad_variant_id"), str) or not item["ad_variant_id"].strip():
                    errors.append(f"`allocations[{idx}].ad_variant_id` must be a non-empty string.")
                if not _extract_scope_id(item):
                    errors.append(f"`allocations[{idx}]` missing valid `scope.scope_id`.")
                amt = item.get("allocation_usd")
                if not _is_real_number(amt) or float(amt) < 0:
                    errors.append(f"`allocations[{idx}].allocation_usd` must be a non-negative number.")

    # evidence_based_findings
    if "evidence_based_findings" in decision:
        if not isinstance(decision["evidence_based_findings"], list):
            errors.append("`evidence_based_findings` must be an array.")

    # decision_metrics
    if "decision_metrics" in decision:
        dms = decision["decision_metrics"]
        if not isinstance(dms, list):
            errors.append("`decision_metrics` must be an array.")
        else:
            for idx, dm in enumerate(dms):
                if not isinstance(dm, dict):
                    errors.append(f"`decision_metrics[{idx}]` must be an object.")
                    continue
                if not isinstance(dm.get("ad_variant_id"), str) or not dm["ad_variant_id"].strip():
                    errors.append(f"`decision_metrics[{idx}].ad_variant_id` must be a non-empty string.")
                if not _extract_scope_id(dm):
                    errors.append(f"`decision_metrics[{idx}]` missing valid `scope.scope_id`.")
                for sub_key in ("primary", "secondary"):
                    sub = dm.get(sub_key)
                    if not isinstance(sub, dict):
                        errors.append(f"`decision_metrics[{idx}].{sub_key}` must be an object.")
                        continue
                    if not isinstance(sub.get("name"), str) or not sub["name"].strip():
                        errors.append(f"`decision_metrics[{idx}].{sub_key}.name` must be a non-empty string.")
                    st = sub.get("status")
                    if st not in PERMITTED_METRIC_STATUSES:
                        errors.append(
                            f"`decision_metrics[{idx}].{sub_key}.status` invalid ({st!r}); "
                            f"permitted={sorted(PERMITTED_METRIC_STATUSES)}."
                        )
                    val = sub.get("value")
                    if val is not None and not _is_real_number(val):
                        errors.append(f"`decision_metrics[{idx}].{sub_key}.value` must be number or null.")
                sec = dm.get("secondary")
                if isinstance(sec, dict):
                    op = sec.get("operator")
                    if op not in PERMITTED_OPERATORS:
                        errors.append(f"`decision_metrics[{idx}].secondary.operator` invalid: {op!r}.")
                    ml = sec.get("meets_limit")
                    if ml is not None and not isinstance(ml, bool):
                        errors.append(f"`decision_metrics[{idx}].secondary.meets_limit` must be boolean or null.")

    # creative_recommendations
    if "creative_recommendations" in decision:
        crecs = decision["creative_recommendations"]
        if not isinstance(crecs, list):
            errors.append("`creative_recommendations` must be an array.")
        else:
            for idx, cr in enumerate(crecs):
                if not isinstance(cr, dict):
                    errors.append(f"`creative_recommendations[{idx}]` must be an object.")
                    continue
                if not isinstance(cr.get("element"), str) or not cr["element"].strip():
                    errors.append(f"`creative_recommendations[{idx}].element` must be a non-empty string.")
                if not isinstance(cr.get("proposed_change"), str) or not cr["proposed_change"].strip():
                    errors.append(f"`creative_recommendations[{idx}].proposed_change` must be a non-empty string.")

    # comparisons
    if "comparisons" in decision:
        comps = decision["comparisons"]
        if not isinstance(comps, list):
            errors.append("`comparisons` must be an array.")
        else:
            for idx, cmp in enumerate(comps):
                if not isinstance(cmp, dict):
                    errors.append(f"`comparisons[{idx}]` must be an object.")
                    continue
                st = cmp.get("status")
                if st not in PERMITTED_COMPARISON_STATUSES:
                    errors.append(f"`comparisons[{idx}].status` invalid ({st!r}); permitted=['analyzed', 'proposed'].")
                if st == "proposed" and cmp.get("comparison_id") is not None:
                    errors.append(f"`comparisons[{idx}].comparison_id` must be null when status == 'proposed'.")
                if st == "analyzed":
                    if not isinstance(cmp.get("comparison_id"), str) or not cmp["comparison_id"].strip():
                        errors.append(f"`comparisons[{idx}].comparison_id` must be a non-empty string when status == 'analyzed'.")
                    if not isinstance(cmp.get("finding"), str) or not cmp["finding"].strip():
                        errors.append(f"`comparisons[{idx}].finding` required when status == 'analyzed'.")
                if st == "proposed" and (not isinstance(cmp.get("decision_rule"), str) or not cmp["decision_rule"].strip()):
                    errors.append(f"`comparisons[{idx}].decision_rule` required when status == 'proposed'.")
                for list_k in ("arms", "varied", "held_fixed"):
                    if not isinstance(cmp.get(list_k), list):
                        errors.append(f"`comparisons[{idx}].{list_k}` must be an array of strings.")

    # evidence_refs
    if "evidence_refs" in decision:
        erefs = decision["evidence_refs"]
        if not isinstance(erefs, list):
            errors.append("`evidence_refs` must be an array.")
        else:
            for idx, er in enumerate(erefs):
                if not isinstance(er, dict):
                    errors.append(f"`evidence_refs[{idx}]` must be an object.")
                    continue
                if not isinstance(er.get("source_id"), str) or not er["source_id"].strip():
                    errors.append(f"`evidence_refs[{idx}].source_id` must be a non-empty string.")
                if not isinstance(er.get("detail"), str) or not er["detail"].strip():
                    errors.append(f"`evidence_refs[{idx}].detail` must be a non-empty string.")

    return errors


def validate_budget(
    decision: dict[str, Any],
    requested_budget_usd: float,
    tolerance: float = BUDGET_TOLERANCE_USD,
) -> list[str]:
    """Validate sum(allocations) + unallocated_budget == requested_budget within $0.000001."""
    errors: list[str] = []
    allocs = decision.get("allocations") or []
    unalloc = decision.get("unallocated_budget_usd")
    if not _is_real_number(unalloc):
        return ["Budget validation failed: `unallocated_budget_usd` is missing or non-numeric."]
    if float(unalloc) < -tolerance:
        errors.append(f"Negative `unallocated_budget_usd`: {unalloc}")

    alloc_sum = 0.0
    for idx, item in enumerate(allocs):
        amt = item.get("allocation_usd") if isinstance(item, dict) else None
        if not _is_real_number(amt) or float(amt) < -tolerance:
            errors.append(f"Invalid `allocation_usd` at index {idx}: {amt!r}")
            return errors
        alloc_sum += float(amt)

    total = alloc_sum + float(unalloc)
    diff = abs(total - float(requested_budget_usd))
    if diff > tolerance:
        errors.append(
            f"Budget reconciliation failed: sum(allocations)={alloc_sum:.6f} + "
            f"unallocated={float(unalloc):.6f} = {total:.6f} != requested budget {float(requested_budget_usd):.6f} "
            f"(diff={diff:.6f} > tolerance={tolerance:.6f})."
        )
    return errors


def validate_eligibility(
    decision: dict[str, Any],
    ctx: CaseVerificationContext,
) -> list[str]:
    """Enforce database allowlist + independent peer/ineligible/prohibited pair rejection."""
    errors: list[str] = []
    seen_pairs: dict[tuple[str, str], int] = {}

    for idx, alloc in enumerate(decision.get("allocations") or []):
        aid = alloc.get("ad_variant_id")
        sid = _extract_scope_id(alloc)
        amt = float(alloc.get("allocation_usd") or 0.0)
        if amt <= 0:
            continue
        pair = (aid, sid)
        seen_pairs[pair] = seen_pairs.get(pair, 0) + 1
        if seen_pairs[pair] > 1:
            errors.append(f"Duplicate funded allocation for `{aid}@{sid}` in `allocations`.")

        if aid in ctx.peer_ad_ids:
            errors.append(f"Peer advertisement funded (`{aid}@{sid}`, ${amt:.2f}); peer ads are benchmarks only.")
            continue
        if aid not in ctx.client_ad_ids:
            errors.append(f"Unknown or non-campaign ad `{aid}` at `{sid}` (not in campaign `{ctx.campaign_id}`).")
            continue
        if sid in ctx.ineligible_scope_ids:
            errors.append(f"Ineligible scope funded (`{aid}@{sid}`): database marks `eligible=0`.")
            continue
        if sid not in ctx.eligible_scope_ids:
            errors.append(f"Unknown or out-of-case scope `{sid}` (does not belong to `{ctx.case_id}`).")
            continue

        if pair in ctx.prohibited_pairs:
            errors.append(
                f"Prohibited pair `{aid}@{sid}` funded (${amt:.2f}): reason={ctx.prohibited_pairs[pair]}."
            )
        elif pair not in ctx.allowlist_pairs:
            errors.append(
                f"Unverified/unpermitted pair `{aid}@{sid}` not in verified DB eligibility allowlist."
            )
    return errors


def validate_and_correct_capacity(
    decision: dict[str, Any],
    ctx: CaseVerificationContext,
    allow_auto_correct: bool = True,
) -> tuple[dict[str, Any], list[str], list[str], bool]:
    """Validate ad limits, remaining capacity, and scope caps; trim ONLY minor unambiguous excess."""
    d = copy.deepcopy(decision)
    errors: list[str] = []
    auto_notes: list[str] = []
    material_change = False

    allocs = d.get("allocations") or []
    # Step 1: Check individual ad/scope effective caps (includes ad_max, scope_max, remaining_capacity==0)
    for idx, alloc in enumerate(allocs):
        aid = alloc.get("ad_variant_id")
        sid = _extract_scope_id(alloc)
        amt = float(alloc.get("allocation_usd") or 0.0)
        if amt <= 0:
            continue
        pt = ctx.pair_truth.get((aid, sid))
        if pt is None:
            continue
        eff_cap = pt.effective_spend_cap_usd
        if eff_cap is not None and amt > float(eff_cap) + BUDGET_TOLERANCE_USD:
            excess = amt - float(eff_cap)
            # Only auto-correct when eff_cap > 0 AND trim is minor/unambiguous (non-material)
            is_minor = (
                allow_auto_correct
                and float(eff_cap) > 0
                and (excess <= MAX_NONMATERIAL_TRIM_USD or (excess / max(amt, 1e-9)) <= MAX_NONMATERIAL_TRIM_FRACTION)
            )
            if is_minor:
                alloc["allocation_usd"] = round(float(eff_cap), 6)
                d["unallocated_budget_usd"] = round(float(d["unallocated_budget_usd"]) + excess, 6)
                auto_notes.append(
                    f"Auto-trimmed `{aid}@{sid}` from ${amt:.2f} to verified effective cap ${float(eff_cap):.2f}; "
                    f"returned ${excess:.2f} to `unallocated_budget_usd`."
                )
            else:
                material_change = True
                errors.append(
                    f"Capacity exceeded for `{aid}@{sid}`: allocated ${amt:.2f} > verified effective cap "
                    f"${float(eff_cap):.2f} (ad_max={pt.ad_max_spend_usd}, scope_max={pt.scope_max_spend_usd}, "
                    f"remaining_capacity={pt.remaining_capacity}); excess ${excess:.2f} is material or zero-cap."
                )

    # Step 2: Check aggregate spend per scope across multiple ads in the same scope
    scope_indices: dict[str, list[int]] = {}
    for idx, alloc in enumerate(allocs):
        sid = _extract_scope_id(alloc)
        amt = float(alloc.get("allocation_usd") or 0.0)
        if sid and amt > 0:
            scope_indices.setdefault(sid, []).append(idx)

    for sid, idxs in scope_indices.items():
        sc_max = ctx.scope_max_spend.get(sid)
        if sc_max is None:
            continue
        tot = sum(float(allocs[i]["allocation_usd"]) for i in idxs)
        if tot > float(sc_max) + BUDGET_TOLERANCE_USD:
            excess = tot - float(sc_max)
            # Multi-ad conflict within same scope is ambiguous -> require regeneration (do NOT pick winners silently)
            if len(idxs) > 1 or not allow_auto_correct or not (
                excess <= MAX_NONMATERIAL_TRIM_USD or (excess / max(tot, 1e-9)) <= MAX_NONMATERIAL_TRIM_FRACTION
            ):
                material_change = True
                errors.append(
                    f"Scope cap exceeded on `{sid}` across ads ({len(idxs)} allocations): total ${tot:.2f} > "
                    f"scope `max_spend_usd`=${float(sc_max):.2f} (excess ${excess:.2f})."
                )
            else:
                i0 = idxs[0]
                allocs[i0]["allocation_usd"] = round(float(sc_max), 6)
                d["unallocated_budget_usd"] = round(float(d["unallocated_budget_usd"]) + excess, 6)
                auto_notes.append(
                    f"Auto-trimmed sole scope allocation `{allocs[i0].get('ad_variant_id')}@{sid}` "
                    f"from ${tot:.2f} to scope cap ${float(sc_max):.2f}; returned ${excess:.2f} to unallocated."
                )

    return d, errors, auto_notes, material_change


def validate_objective_and_secondary(
    decision: dict[str, Any],
    ctx: CaseVerificationContext,
) -> tuple[list[str], list[str]]:
    """Enforce secondary metrics as HARD CONSTRAINTS and recalculate requested objective math."""
    sec_errors: list[str] = []
    obj_errors: list[str] = []

    # 1. Hard secondary constraint on every funded allocation
    for alloc in decision.get("allocations") or []:
        aid = alloc.get("ad_variant_id")
        sid = _extract_scope_id(alloc)
        amt = float(alloc.get("allocation_usd") or 0.0)
        if amt <= 0:
            continue
        pt = ctx.pair_truth.get((aid, sid))
        if pt is None:
            continue
        if pt.has_pending_outcome or pt.outcome_status != "confirmed":
            sec_errors.append(
                f"Funded `{aid}@{sid}` without confirmed primary outcome by `as_of` (`outcome_status={pt.outcome_status}`)."
            )
        if pt.secondary_status != "confirmed":
            sec_errors.append(
                f"Secondary hard constraint unsettled for `{aid}@{sid}`: "
                f"`{ctx.secondary_metric}` is `{pt.secondary_status}` as of `{ctx.as_of}`; cannot fund unsettled option."
            )
        elif pt.meets_secondary_limit is False:
            sec_errors.append(
                f"Secondary hard constraint VIOLATED for `{aid}@{sid}`: `{ctx.secondary_metric}`={pt.secondary_rate_pct}% "
                f"fails `{ctx.secondary_operator} {ctx.secondary_limit_pct}%`."
            )

    # 2. Verify primary objective consistency & math on decision_metrics
    expected_obj_aliases = {
        "cost_per_outcome": {"cost_per_outcome", "cost_per_confirmed_outcome", "cpo", "cpa"},
        "max_confirmed_outcomes": {"max_confirmed_outcomes", "confirmed_outcomes", "outcomes", "max_outcomes"},
        "net_value": {"net_value", "net_contribution"},
    }
    allowed_aliases = expected_obj_aliases.get(ctx.objective, {ctx.objective})

    for idx, dm in enumerate(decision.get("decision_metrics") or []):
        if not isinstance(dm, dict):
            continue
        aid = dm.get("ad_variant_id")
        sid = _extract_scope_id(dm)
        pt = ctx.pair_truth.get((aid, sid))
        if pt is None:
            continue

        prim = dm.get("primary") or {}
        pname = str(prim.get("name") or "").strip().lower().replace(" ", "_")
        if pname and pname not in allowed_aliases and ctx.objective not in pname:
            obj_errors.append(
                f"`decision_metrics[{idx}]` primary metric `{prim.get('name')}` mismatches requested objective `{ctx.objective}`."
            )

        pval = prim.get("value")
        pstatus = prim.get("status")

        # Zero / pending / unavailable confirmed outcomes must NEVER have numeric cost_per_outcome!
        if ctx.objective == "cost_per_outcome" and (
            pt.confirmed_outcomes is None or pt.confirmed_outcomes <= 0 or pt.has_pending_outcome
        ):
            if pval is not None:
                obj_errors.append(
                    f"`decision_metrics[{idx}]` ({aid}@{sid}) reported numeric primary value {pval} "
                    f"even though confirmed_outcomes={pt.confirmed_outcomes}, pending={pt.has_pending_outcome}."
                )

        if pt.primary_metric_status == "pending" and pstatus == "confirmed":
            obj_errors.append(
                f"`decision_metrics[{idx}]` ({aid}@{sid}) labeled pending outcome as `confirmed`."
            )
        elif pt.primary_metric_status == "confirmed" and pt.primary_metric_value is not None and _is_real_number(pval):
            # Allow reasonable rounding tolerance ($0.05 on CPO/net_value or 1% relative)
            tol = max(0.05, abs(pt.primary_metric_value) * 0.015)
            if abs(float(pval) - pt.primary_metric_value) > tol:
                obj_errors.append(
                    f"`decision_metrics[{idx}]` ({aid}@{sid}) primary `{ctx.objective}` value {pval} contradicts "
                    f"recalculated DB truth {pt.primary_metric_value} (spend={pt.spend_usd}, outcomes={pt.confirmed_outcomes})."
                )

        # Verify secondary metric values & compliance flags in decision_metrics
        sec = dm.get("secondary") or {}
        sval = sec.get("value")
        sstatus = sec.get("status")
        smeets = sec.get("meets_limit")
        if pt.secondary_status == "pending" and sstatus == "confirmed":
            sec_errors.append(
                f"`decision_metrics[{idx}]` ({aid}@{sid}) marked unsettled secondary `{ctx.secondary_metric}` as `confirmed`."
            )
        if pt.secondary_status in ("pending", "unavailable") and smeets is True:
            sec_errors.append(
                f"`decision_metrics[{idx}]` ({aid}@{sid}) set `meets_limit=true` despite `{pt.secondary_status}` secondary status."
            )
        if pt.secondary_status == "confirmed" and pt.secondary_rate_pct is not None:
            if _is_real_number(sval) and abs(float(sval) - pt.secondary_rate_pct) > max(0.15, abs(pt.secondary_rate_pct) * 0.02):
                sec_errors.append(
                    f"`decision_metrics[{idx}]` ({aid}@{sid}) secondary value {sval}% disagrees with "
                    f"verified DB rate {pt.secondary_rate_pct}%."
                )
            if smeets is not None and pt.meets_secondary_limit is not None and smeets != pt.meets_secondary_limit:
                sec_errors.append(
                    f"`decision_metrics[{idx}]` ({aid}@{sid}) `meets_limit={smeets}` contradicts verified compliance `{pt.meets_secondary_limit}`."
                )

    return sec_errors, obj_errors


def validate_evidence(
    decision: dict[str, Any],
    ctx: CaseVerificationContext,
) -> tuple[list[str], list[str], list[str]]:
    """Verify evidence references, temporal cutoff, client vs peer separation, numerical claims, and rationale consistency."""
    ev_errors: list[str] = []
    sem_errors: list[str] = []
    warnings: list[str] = []

    # 1. Check evidence_refs source IDs exist, belong to case/campaign, and are NOT post-as_of
    for idx, er in enumerate(decision.get("evidence_refs") or []):
        sid = (er.get("source_id") or "").strip() if isinstance(er, dict) else ""
        if not sid:
            continue
        if sid in ctx.future_source_ids:
            ev_errors.append(
                f"Temporal violation in `evidence_refs[{idx}]`: `{sid}` was reported AFTER `as_of={ctx.as_of}`."
            )
        elif sid not in ctx.valid_source_ids:
            ev_errors.append(
                f"Invalid/unverified `source_id` in `evidence_refs[{idx}]`: `{sid}` does not exist in campaign `{ctx.campaign_id}` / case `{ctx.case_id}` by `{ctx.as_of}`."
            )

    # 2. Check evidence_based_findings & comparisons source_ids and claims
    for idx, f_item in enumerate(decision.get("evidence_based_findings") or []):
        if not isinstance(f_item, dict):
            continue
        for src in f_item.get("source_ids") or []:
            if isinstance(src, str) and src.strip():
                s_clean = src.strip()
                if s_clean in ctx.future_source_ids:
                    ev_errors.append(f"Temporal violation in `evidence_based_findings[{idx}]`: `{s_clean}` reported after `as_of`.")
                elif s_clean not in ctx.valid_source_ids:
                    ev_errors.append(f"Invalid `source_id` `{s_clean}` in `evidence_based_findings[{idx}]`.")

    for idx, cmp in enumerate(decision.get("comparisons") or []):
        if not isinstance(cmp, dict):
            continue
        if cmp.get("status") == "analyzed":
            cid = cmp.get("comparison_id")
            if cid and cid not in ctx.ab_comparisons:
                if cid in ctx.future_source_ids:
                    ev_errors.append(f"Temporal violation: `comparisons[{idx}]` cites post-`as_of` comparison `{cid}`.")
                else:
                    ev_errors.append(f"Unknown or unverified `comparison_id` `{cid}` in `comparisons[{idx}]`.")

    # 3. Verify creative_recommendations cite valid ad IDs and valid source_ids if provided
    for idx, cr in enumerate(decision.get("creative_recommendations") or []):
        if not isinstance(cr, dict):
            continue
        cr_aid = cr.get("ad_variant_id")
        if isinstance(cr_aid, str) and cr_aid.strip() and cr_aid.strip() not in ctx.all_campaign_ad_ids:
            sem_errors.append(
                f"`creative_recommendations[{idx}]` references unknown or unrelated `ad_variant_id` `{cr_aid}`."
            )
        cr_src = cr.get("source_id")
        if isinstance(cr_src, str) and cr_src.strip():
            s_clean = cr_src.strip()
            if s_clean in ctx.future_source_ids:
                ev_errors.append(f"`creative_recommendations[{idx}]` cites post-`as_of` source `{s_clean}`.")
            elif s_clean not in ctx.valid_source_ids:
                ev_errors.append(f"`creative_recommendations[{idx}]` cites unknown `source_id` `{s_clean}`.")

    # 4. Numerical claim verification on decision_metrics (spend, qualifying_outcomes)
    for idx, dm in enumerate(decision.get("decision_metrics") or []):
        if not isinstance(dm, dict):
            continue
        aid = dm.get("ad_variant_id")
        sid = _extract_scope_id(dm)
        if aid in ctx.peer_ad_ids:
            # Peer metrics must not be presented as fundable client options
            continue
        pt = ctx.pair_truth.get((aid, sid))
        if pt is None:
            continue
        dm_spend = dm.get("spend_usd")
        dm_out = dm.get("qualifying_outcomes")
        if pt.spend_usd is not None and _is_real_number(dm_spend) and abs(float(dm_spend) - pt.spend_usd) > 0.05:
            ev_errors.append(
                f"Numerical mismatch in `decision_metrics[{idx}]` ({aid}@{sid}): `spend_usd`={dm_spend} != DB spend {pt.spend_usd}."
            )
        if pt.has_pending_outcome or pt.outcome_status != "confirmed":
            if dm_out is not None and _is_real_number(dm_out):
                ev_errors.append(
                    f"Unsettled outcome reported numerically in `decision_metrics[{idx}]` ({aid}@{sid}): "
                    f"`qualifying_outcomes`={dm_out} while DB status is `{pt.outcome_status}`."
                )
        elif pt.confirmed_outcomes is not None and _is_real_number(dm_out) and abs(float(dm_out) - pt.confirmed_outcomes) > 0.01:
            ev_errors.append(
                f"Numerical mismatch in `decision_metrics[{idx}]` ({aid}@{sid}): "
                f"`qualifying_outcomes`={dm_out} != DB confirmed outcomes {pt.confirmed_outcomes}."
            )

    # 5. Funded allocations must cite client evidence (not only peer evidence!)
    funded_pairs = [
        (a.get("ad_variant_id"), _extract_scope_id(a))
        for a in (decision.get("allocations") or [])
        if isinstance(a, dict) and float(a.get("allocation_usd") or 0.0) > 0
    ]
    if funded_pairs:
        dm_pairs = {
            (dm.get("ad_variant_id"), _extract_scope_id(dm))
            for dm in (decision.get("decision_metrics") or [])
            if isinstance(dm, dict)
        }
        for fp in funded_pairs:
            if fp not in dm_pairs:
                warnings.append(
                    f"Funded pair `{fp[0]}@{fp[1]}` is missing a corresponding entry in `decision_metrics`."
                )
        cited_client = [
            er.get("source_id")
            for er in (decision.get("evidence_refs") or [])
            if isinstance(er, dict) and er.get("source_id") in ctx.client_source_ids
        ]
        if not cited_client:
            ev_errors.append("Funded allocation lacks any valid client-owned citation in `evidence_refs`.")

    # 6. Semantic contradiction checks on rationale
    rationale = (decision.get("rationale") or "").lower()
    total_allocated = sum(
        float(a.get("allocation_usd") or 0.0)
        for a in (decision.get("allocations") or [])
        if isinstance(a, dict)
    )
    if total_allocated > 0 and re.search(r"\ballocated\s+\$?0(?:\.0+)?\b|\bleft the entire budget unallocated\b", rationale):
        sem_errors.append(
            f"Semantic contradiction: `allocations` totals ${total_allocated:.2f}, but `rationale` claims $0 / entire budget unallocated."
        )
    if total_allocated == 0 and not ctx.has_any_valid_evidence:
        # Good safe handling when evidence unavailable
        pass

    return ev_errors, sem_errors, warnings


def validate_agent_decision(
    raw_decision: dict[str, Any],
    ctx: CaseVerificationContext,
    allow_auto_correct: bool = True,
) -> ValidationReport:
    """Run full independent validation pipeline (re-validating completely after any unambiguous trim)."""
    normalized, norm_notes = normalize_decision_payload(raw_decision)
    schema_errors = validate_schema(normalized, expected_case_id=ctx.case_id)
    if schema_errors:
        return ValidationReport(
            valid=False,
            schema_errors=schema_errors,
            warnings=norm_notes,
            normalized_decision=normalized,
        )

    # Apply unambiguous non-material capacity correction (ONLY if enabled), then validate ALL constraints cleanly
    corrected, cap_errors, auto_notes, material_cap = validate_and_correct_capacity(
        normalized, ctx, allow_auto_correct=allow_auto_correct
    )
    budget_errors = validate_budget(corrected, ctx.budget_usd)
    elig_errors = validate_eligibility(corrected, ctx)
    sec_errors, obj_errors = validate_objective_and_secondary(corrected, ctx)
    ev_errors, sem_errors, ev_warnings = validate_evidence(corrected, ctx)

    all_warnings = [*norm_notes, *ev_warnings]
    is_valid = not any(
        (schema_errors, budget_errors, elig_errors, cap_errors, sec_errors, obj_errors, ev_errors, sem_errors)
    )

    return ValidationReport(
        valid=is_valid,
        schema_errors=schema_errors,
        budget_errors=budget_errors,
        eligibility_errors=elig_errors,
        capacity_errors=cap_errors,
        secondary_errors=sec_errors,
        objective_errors=obj_errors,
        evidence_errors=ev_errors,
        semantic_errors=sem_errors,
        warnings=all_warnings,
        auto_corrections=auto_notes,
        material_change_required=material_cap,
        normalized_decision=corrected,
    )
