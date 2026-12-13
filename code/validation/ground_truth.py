"""Independent read-only database verification context for a marketing request.

Purely deterministic and zero-ML: reuses `code/main.py` SQLite and brief loaders,
enforcing `as_of` cutoff, `effective_on <= as_of`, `reported_on <= as_of`,
latest snapshot selection, client vs peer separation, and objective formulas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import sqlite3
import sys
from typing import Any

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import main as agent_main  # noqa: E402


@dataclass
class PairGroundTruth:
    """Verified cutoff-safe evidence and constraints for one (ad_id, scope_id) pair."""

    ad_id: str
    scope_id: str
    ad_source: str
    scope_eligible: bool
    has_historical_delivery: bool
    delivery_ids: list[str]
    spend_usd: float | None
    impressions: int | None
    clicks: int | None
    confirmed_outcomes: int | None
    has_pending_outcome: bool
    outcome_status: str  # confirmed | pending | unavailable
    primary_metric_value: float | None
    primary_metric_status: str
    secondary_metric_name: str | None
    secondary_rate_pct: float | None
    secondary_status: str
    meets_secondary_limit: bool | None
    scope_max_spend_usd: float | None
    ad_max_spend_usd: float | None
    remaining_capacity: int | None
    effective_spend_cap_usd: float | None
    applicable_limit_id: str | None
    outcome_report_ids: list[str] = field(default_factory=list)
    secondary_report_ids: list[str] = field(default_factory=list)


@dataclass
class CaseVerificationContext:
    """Complete independent truth bundle for validating Gemini's decision as of `as_of`."""

    case_id: str
    campaign_id: str
    as_of: str
    budget_usd: float
    objective: str
    success_event: str
    outcome_value_usd: float | None
    incentive_cost_usd: float | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: float | None
    client_ad_ids: set[str]
    peer_ad_ids: set[str]
    all_campaign_ad_ids: set[str]
    eligible_scope_ids: set[str]
    ineligible_scope_ids: set[str]
    scope_max_spend: dict[str, float | None]
    allowlist_pairs: set[tuple[str, str]]
    prohibited_pairs: dict[tuple[str, str], str]
    pair_truth: dict[tuple[str, str], PairGroundTruth]
    valid_source_ids: set[str]
    client_source_ids: set[str]
    peer_source_ids: set[str]
    future_source_ids: set[str]
    ab_comparisons: dict[str, dict[str, Any]]
    video_segments_by_ad_scope: dict[tuple[str, str], list[dict[str, Any]]]
    has_any_valid_evidence: bool


def calculate_objective_value(
    objective: str,
    spend_usd: float | None,
    confirmed_outcomes: int | None,
    outcome_value_usd: float | None,
    incentive_cost_usd: float | None,
    has_pending: bool = False,
) -> tuple[float | None, str]:
    """Recalculate the requested primary objective value without inventing missing inputs."""
    if has_pending:
        return None, "pending"
    if confirmed_outcomes is None or spend_usd is None:
        return None, "unavailable"

    if objective == "cost_per_outcome":
        if confirmed_outcomes <= 0:
            # Never treat zero confirmed outcomes as zero cost!
            return None, "unavailable"
        return round(float(spend_usd) / float(confirmed_outcomes), 4), "confirmed"

    if objective == "max_confirmed_outcomes":
        return float(confirmed_outcomes), "confirmed"

    if objective == "net_value":
        if outcome_value_usd is None:
            return None, "unavailable"
        unit_val = float(outcome_value_usd) - float(incentive_cost_usd or 0.0)
        return round((float(confirmed_outcomes) * unit_val) - float(spend_usd), 4), "confirmed"

    return None, "unavailable"


def build_case_verification_context(
    case_id: str,
    conns: dict[str, sqlite3.Connection] | None = None,
    include_samples: bool = True,
) -> CaseVerificationContext:
    """Load and verify all admissible case evidence strictly on or before `as_of`."""
    req = agent_main.get_marketing_request(case_id, include_samples=include_samples)
    campaign_id = req["campaign_id"]
    as_of = req["as_of"]
    budget_usd = float(req["budget_usd"] or 0.0)
    objective = req["objective"]
    outcome_val = req.get("outcome_value_usd")
    incentive_cost = req.get("incentive_cost_usd")
    sec_metric = req["secondary_metric"]
    sec_op = req["secondary_operator"]
    sec_limit = req["secondary_limit_pct"]

    def _build(active: dict[str, sqlite3.Connection]) -> CaseVerificationContext:
        ads = agent_main.get_ads_for_campaign(active["ads"], campaign_id, include_peers=True)
        client_ad_ids = {a["ad_id"] for a in ads if a["ad_source"] == "campaign"}
        peer_ad_ids = {a["ad_id"] for a in ads if a["ad_source"] == "peer"}
        all_campaign_ad_ids = client_ad_ids | peer_ad_ids

        scopes = agent_main.get_scopes_for_case(active["case_scopes"], case_id)
        eligible_scope_ids = {s["scope_id"] for s in scopes if s.get("eligible") == 1}
        ineligible_scope_ids = {s["scope_id"] for s in scopes if s.get("eligible") != 1}
        scope_max_spend = {s["scope_id"]: s.get("max_spend_usd") for s in scopes}

        allowlist_pairs: set[tuple[str, str]] = set()
        prohibited_pairs: dict[tuple[str, str], str] = {}
        pair_truth: dict[tuple[str, str], PairGroundTruth] = {}

        valid_source_ids: set[str] = {case_id, campaign_id, *client_ad_ids, *{s["scope_id"] for s in scopes}}
        client_source_ids: set[str] = {case_id, campaign_id, *client_ad_ids, *{s["scope_id"] for s in scopes}}
        peer_source_ids: set[str] = set(peer_ad_ids)
        future_source_ids: set[str] = set()

        # Track post-cutoff report IDs associated with this case/campaign so temporal leakage can be flagged precisely.
        all_case_scope_ids = [s["scope_id"] for s in scopes]
        all_deliv_for_case: list[dict[str, Any]] = []
        if all_case_scope_ids:
            ph_sc = agent_main._in_clause(all_case_scope_ids)
            all_deliv_for_case = [
                dict(r)
                for r in active["delivery_report"].execute(
                    f"SELECT * FROM delivery_report WHERE scope_id IN ({ph_sc})",
                    all_case_scope_ids,
                ).fetchall()
            ]
        all_del_ids = [d["delivery_id"] for d in all_deliv_for_case]
        for d in all_deliv_for_case:
            if d["delivery_date"] > as_of:
                future_source_ids.add(d["delivery_id"])

        if all_del_ids:
            ph_d = agent_main._in_clause(all_del_ids)
            for tbl, col in (
                ("outcome_reports", "report_id"),
                ("secondary_reports", "report_id"),
                ("video_segment_metrics", "segment_report_id"),
                ("ab_tests", "comparison_id"),
            ):
                for r in active[tbl].execute(
                    f"SELECT {col} AS sid, reported_on FROM {tbl} WHERE delivery_id IN ({ph_d})",
                    all_del_ids,
                ).fetchall():
                    if r["reported_on"] and r["reported_on"] > as_of:
                        future_source_ids.add(r["sid"])

        # Inspect every scope x client_ad AND record peer deliveries/scopes
        ab_comparisons: dict[str, dict[str, Any]] = {}
        ab_res = agent_main.tool_get_ab_test_evidence(case_id, as_of, conns=active)
        if "comparisons" in ab_res:
            for comp in ab_res["comparisons"]:
                comp_id = comp["comparison_id"]
                ab_comparisons[comp_id] = comp
                valid_source_ids.add(comp_id)
                client_source_ids.add(comp_id)
                for arm in comp.get("arms", []):
                    for did in arm.get("delivery_ids", []):
                        valid_source_ids.add(did)
                        client_source_ids.add(did)
                    for o in arm.get("delivery_outcomes", []):
                        if o.get("report_id"):
                            valid_source_ids.add(o["report_id"])
                    for sr in arm.get("delivery_secondary_metrics", []):
                        if sr.get("report_id"):
                            valid_source_ids.add(sr["report_id"])

        # Peer benchmarks (for benchmark source ID validation + anti-funding enforcement)
        peer_res = agent_main.tool_get_peer_benchmarks(case_id, as_of, conns=active)
        for pb in peer_res.get("peer_benchmarks", []):
            aid = pb["ad_id"]
            sid = pb["scope"].get("scope_id")
            did = pb["delivery"]["delivery_id"]
            peer_source_ids.add(aid)
            valid_source_ids.add(aid)
            valid_source_ids.add(did)
            peer_source_ids.add(did)
            if sid:
                valid_source_ids.add(sid)
                peer_source_ids.add(sid)
                prohibited_pairs[(aid, sid)] = "peer_ad_non_fundable"
            for o in pb.get("outcome_events", []):
                if o.get("report_id"):
                    valid_source_ids.add(o["report_id"])
                    peer_source_ids.add(o["report_id"])
            for sr in pb.get("secondary_metrics", []):
                if sr.get("report_id"):
                    valid_source_ids.add(sr["report_id"])
                    peer_source_ids.add(sr["report_id"])

        video_segments_by_ad_scope: dict[tuple[str, str], list[dict[str, Any]]] = {}
        has_any_valid_evidence = False

        for s in scopes:
            sid = s["scope_id"]
            sc_elig = s.get("eligible") == 1
            perf = agent_main.tool_get_scope_performance(sid, as_of, conns=active)
            deliveries_by_ad: dict[str, list[dict[str, Any]]] = {}
            for d in perf.get("deliveries", []):
                deliveries_by_ad.setdefault(d["ad_id"], []).append(d)

            for aid in sorted(client_ad_ids):
                lim = agent_main.tool_get_ad_limits(sid, aid, as_of, conns=active)
                eff_cap = lim["effective_spend_cap_usd"]
                rem_cap = lim["remaining_capacity"]
                if rem_cap is not None and rem_cap <= 0:
                    eff_cap = 0.0
                if lim.get("ad_limit_id"):
                    valid_source_ids.add(lim["ad_limit_id"])
                    client_source_ids.add(lim["ad_limit_id"])

                dels = deliveries_by_ad.get(aid, [])
                has_deliv = len(dels) > 0
                del_ids = [d["delivery_id"] for d in dels]
                for did in del_ids:
                    valid_source_ids.add(did)
                    client_source_ids.add(did)

                # Video segments for valid client deliveries
                if has_deliv:
                    vseg = agent_main.tool_get_video_segment_evidence(sid, aid, as_of, conns=active)
                    segs = vseg.get("segments", [])
                    if segs:
                        video_segments_by_ad_scope[(aid, sid)] = segs
                        for seg in segs:
                            valid_source_ids.add(seg["segment_report_id"])
                            client_source_ids.add(seg["segment_report_id"])

                spend_sum = round(sum(float(d["spend_usd"]) for d in dels), 4) if has_deliv else None
                impr_sum = sum(int(d["impressions"]) for d in dels) if has_deliv else None
                clicks_sum = sum(int(d["clicks"]) for d in dels) if has_deliv else None

                # Collect latest outcome and secondary statuses safely
                conf_counts = [
                    d["confirmed_outcomes"]
                    for d in dels
                    if d["confirmed_outcomes"] is not None
                ]
                any_pending_out = any(d["pending_outcomes_count"] > 0 for d in dels)
                outcome_rep_ids: list[str] = []
                for d in dels:
                    for o in d.get("outcome_events", []) + d.get("funnel_events", []):
                        if o.get("report_id"):
                            outcome_rep_ids.append(o["report_id"])
                            valid_source_ids.add(o["report_id"])
                            client_source_ids.add(o["report_id"])

                if not has_deliv:
                    out_status = "unavailable"
                    conf_total = None
                elif any_pending_out:
                    out_status = "pending"
                    conf_total = sum(conf_counts) if conf_counts else None
                elif conf_counts and len(conf_counts) == len(dels):
                    out_status = "confirmed"
                    conf_total = sum(conf_counts)
                else:
                    out_status = "unavailable"
                    conf_total = None

                # Secondary metrics (pool numerators/denominators across multi-delivery pair if confirmed)
                sec_rep_ids: list[str] = []
                sec_num_sum = 0
                sec_den_sum = 0
                sec_statuses: list[str] = []
                for d in dels:
                    for sm in d.get("secondary_metrics", []):
                        if sm.get("report_id"):
                            sec_rep_ids.append(sm["report_id"])
                            valid_source_ids.add(sm["report_id"])
                            client_source_ids.add(sm["report_id"])
                        if sm.get("metric") == sec_metric:
                            sec_statuses.append(sm["status"])
                            if (
                                sm["status"] == "confirmed"
                                and sm.get("numerator") is not None
                                and sm.get("denominator")
                            ):
                                sec_num_sum += int(sm["numerator"])
                                sec_den_sum += int(sm["denominator"])

                if not has_deliv or not sec_statuses:
                    sec_status = "unavailable"
                    sec_rate = None
                    meets_sec = None
                elif any(st == "pending" for st in sec_statuses):
                    sec_status = "pending"
                    sec_rate = None
                    meets_sec = None
                elif any(st == "unavailable" for st in sec_statuses) or sec_den_sum <= 0:
                    sec_status = "unavailable"
                    sec_rate = None
                    meets_sec = None
                else:
                    sec_status = "confirmed"
                    sec_rate = round((sec_num_sum / sec_den_sum) * 100.0, 4)
                    meets_sec = agent_main._check_secondary_compliance(sec_rate, sec_op, sec_limit)

                prim_val, prim_status = calculate_objective_value(
                    objective=objective,
                    spend_usd=spend_sum,
                    confirmed_outcomes=conf_total,
                    outcome_value_usd=outcome_val,
                    incentive_cost_usd=incentive_cost,
                    has_pending=any_pending_out,
                )

                if has_deliv and out_status == "confirmed":
                    has_any_valid_evidence = True

                pt = PairGroundTruth(
                    ad_id=aid,
                    scope_id=sid,
                    ad_source="campaign",
                    scope_eligible=sc_elig,
                    has_historical_delivery=has_deliv,
                    delivery_ids=del_ids,
                    spend_usd=spend_sum,
                    impressions=impr_sum,
                    clicks=clicks_sum,
                    confirmed_outcomes=conf_total,
                    has_pending_outcome=any_pending_out,
                    outcome_status=out_status,
                    primary_metric_value=prim_val,
                    primary_metric_status=prim_status,
                    secondary_metric_name=sec_metric,
                    secondary_rate_pct=sec_rate,
                    secondary_status=sec_status,
                    meets_secondary_limit=meets_sec,
                    scope_max_spend_usd=s.get("max_spend_usd"),
                    ad_max_spend_usd=lim["ad_max_spend_usd"],
                    remaining_capacity=rem_cap,
                    effective_spend_cap_usd=eff_cap,
                    applicable_limit_id=lim["ad_limit_id"],
                    outcome_report_ids=outcome_rep_ids,
                    secondary_report_ids=sec_rep_ids,
                )
                pair_truth[(aid, sid)] = pt

                # Allowlist vs prohibited classification
                if not sc_elig:
                    prohibited_pairs[(aid, sid)] = "ineligible_scope"
                elif eff_cap is not None and eff_cap <= 0:
                    prohibited_pairs[(aid, sid)] = "zero_remaining_capacity_or_spend_cap"
                elif not has_deliv:
                    prohibited_pairs[(aid, sid)] = "no_confirmed_delivery_evidence_in_scope"
                else:
                    allowlist_pairs.add((aid, sid))

        return CaseVerificationContext(
            case_id=case_id,
            campaign_id=campaign_id,
            as_of=as_of,
            budget_usd=budget_usd,
            objective=objective,
            success_event=req["success_event"],
            outcome_value_usd=outcome_val,
            incentive_cost_usd=incentive_cost,
            secondary_metric=sec_metric,
            secondary_operator=sec_op,
            secondary_limit_pct=sec_limit,
            client_ad_ids=client_ad_ids,
            peer_ad_ids=peer_ad_ids,
            all_campaign_ad_ids=all_campaign_ad_ids,
            eligible_scope_ids=eligible_scope_ids,
            ineligible_scope_ids=ineligible_scope_ids,
            scope_max_spend=scope_max_spend,
            allowlist_pairs=allowlist_pairs,
            prohibited_pairs=prohibited_pairs,
            pair_truth=pair_truth,
            valid_source_ids=valid_source_ids,
            client_source_ids=client_source_ids,
            peer_source_ids=peer_source_ids,
            future_source_ids=future_source_ids,
            ab_comparisons=ab_comparisons,
            video_segments_by_ad_scope=video_segments_by_ad_scope,
            has_any_valid_evidence=has_any_valid_evidence,
        )

    if conns is not None:
        return _build(conns)
    with agent_main.dataset_connections() as managed:
        return _build(managed)
