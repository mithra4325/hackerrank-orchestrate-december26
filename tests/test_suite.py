"""Comprehensive unit, negative, boundary, regression, integration, and failure-injection tests."""

from __future__ import annotations

import copy
import csv
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
CODE_DIR = REPO_ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import main as agent_main  # noqa: E402
from validation import (  # noqa: E402
    BUDGET_TOLERANCE_USD,
    OUTPUT_CSV_COLUMNS,
    ToolBudgetState,
    build_case_verification_context,
    build_tool_budget_aware_tools,
    format_output_csv_row,
    normalize_decision_payload,
    run_validated_agent,
    validate_agent_decision,
    validate_and_correct_capacity,
    validate_budget,
    validate_eligibility,
    validate_evidence,
    validate_objective_and_secondary,
    validate_output_csv,
    validate_schema,
    write_validated_output_csv,
)


def _sample_ground_truth_decision(case_id: str) -> dict:
    """Load one valid baseline decision directly from sample_output.csv + request metadata for tests."""
    req = agent_main.get_marketing_request(case_id, include_samples=True)
    with (REPO_ROOT / "dataset" / "sample_output.csv").open("r", encoding="utf-8", newline="") as f:
        row = next(r for r in csv.DictReader(f) if r["case_id"] == case_id)
    return {
        "case_id": case_id,
        "objective_interpretation": {
            "primary_objective": req["objective"],
            "success_event": req["success_event"],
            "secondary_constraint": f"{req['secondary_metric']} {req['secondary_operator']} {req['secondary_limit_pct']}%",
            "budget_usd": float(req["budget_usd"]),
            "as_of": req["as_of"],
            "key_rules": ["Respect as_of", "Respect secondary hard limit"],
        },
        "evidence_based_findings": [],
        "allocations": json.loads(row["allocations_json"]),
        "unallocated_budget_usd": float(row["unallocated_budget_usd"]),
        "decision_metrics": json.loads(row["decision_metrics_json"]),
        "creative_recommendations": json.loads(row["creative_recommendations_json"]),
        "comparisons": json.loads(row["comparisons_json"]),
        "evidence_refs": json.loads(row["evidence_refs_json"]),
        "rationale": row["rationale"],
    }


class _FakeChat:
    def __init__(self, responses_or_excs, on_send_hook=None):
        self._queue = list(responses_or_excs)
        self._on_send_hook = on_send_hook
        self.sent_messages: list[str] = []
        self.sent_configs: list = []

        def _gen(prompt_or_msg, **kwargs):
            nxt = self._queue.pop(0)
            if isinstance(nxt, Exception):
                raise nxt
            if isinstance(nxt, str):
                return SimpleNamespace(
                    text=nxt,
                    usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=50, total_token_count=150),
                )
            return nxt

        self._modules = SimpleNamespace(generate_content=_gen)

    def send_message(self, message, config=None):
        self.sent_messages.append(message)
        self.sent_configs.append(config)
        if self._on_send_hook:
            self._on_send_hook(message, config)
        return self._modules.generate_content(message)


class _FakeGeminiClient:
    """Fake google.genai.Client supporting per-model chat response/failure scripts."""

    def __init__(self, available_models, scripts_by_model, on_send_hook=None):
        self._available = list(available_models)
        self._scripts = {k: list(v) for k, v in scripts_by_model.items()}
        self._on_send_hook = on_send_hook
        self.created_chats: list[tuple[str, _FakeChat]] = []
        self.models = SimpleNamespace(
            list=lambda: [
                SimpleNamespace(name=m, supported_actions=["generateContent"])
                for m in self._available
            ]
        )
        parent = self

        class _Chats:
            def create(self, model, config=None):
                script = parent._scripts.get(model, [])
                chat = _FakeChat(script, on_send_hook=parent._on_send_hook)
                parent.created_chats.append((model, chat))
                return chat

        self.chats = _Chats()


class ValidationUnitAndBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx_01 = build_case_verification_context("case_01", include_samples=True)
        cls.ctx_02 = build_case_verification_context("case_02", include_samples=True)
        cls.ctx_12 = build_case_verification_context("case_12", include_samples=True)
        cls.ctx_13 = build_case_verification_context("case_13", include_samples=True)
        cls.valid_01 = _sample_ground_truth_decision("case_01")
        cls.valid_12 = _sample_ground_truth_decision("case_12")
        cls.valid_13 = _sample_ground_truth_decision("case_13")

    def test_valid_baseline_and_normalizer(self):
        # Convert nested scope -> flat scope_id, ensure normalize_decision_payload cleanly normalizes
        d = copy.deepcopy(self.valid_01)
        d["allocations"][0]["scope_id"] = d["allocations"][0].pop("scope")["scope_id"]
        d["rationale"] = "  " + d["rationale"] + "  "
        rep = validate_agent_decision(d, self.ctx_01)
        self.assertTrue(rep.valid, msg=rep.all_errors)
        self.assertEqual(rep.normalized_decision["allocations"][0]["scope"]["scope_id"], "scope_110")

    def test_budget_boundaries_exact_within_and_beyond_tolerance(self):
        # Exact
        self.assertEqual(validate_budget(self.valid_01, 180.0), [])
        # Within $0.000001 tolerance
        d_in = copy.deepcopy(self.valid_01)
        d_in["unallocated_budget_usd"] = 15.0 + 5e-7
        self.assertEqual(validate_budget(d_in, 180.0), [])
        # Beyond $0.000001 tolerance
        d_out = copy.deepcopy(self.valid_01)
        d_out["unallocated_budget_usd"] = 15.0 + 2e-6
        errs = validate_budget(d_out, 180.0)
        self.assertEqual(len(errs), 1)
        self.assertIn("tolerance", errs[0].lower())

    def test_eligibility_negative_peer_ineligible_and_unknown(self):
        # 1. Peer ad funded
        peer_ad = sorted(self.ctx_01.peer_ad_ids)[0]
        d_peer = copy.deepcopy(self.valid_01)
        d_peer["allocations"].append({"ad_variant_id": peer_ad, "scope": {"scope_id": "scope_110"}, "allocation_usd": 10})
        errs = validate_eligibility(d_peer, self.ctx_01)
        self.assertTrue(any("peer advertisement" in e.lower() for e in errs))

        # 2. Ineligible scope funded (use case_02 which has ineligible scope_35)
        valid_02 = _sample_ground_truth_decision("case_02")
        inelig_sid = sorted(self.ctx_02.ineligible_scope_ids)[0]
        client_ad_02 = sorted(self.ctx_02.client_ad_ids)[0]
        d_inelig = copy.deepcopy(valid_02)
        d_inelig["allocations"].append({"ad_variant_id": client_ad_02, "scope": {"scope_id": inelig_sid}, "allocation_usd": 10})
        errs2 = validate_eligibility(d_inelig, self.ctx_02)
        self.assertTrue(any("ineligible scope" in e.lower() for e in errs2))

    def test_capacity_exact_minor_autocorrect_and_material_rejection(self):
        # 1. Exactly at cap -> passes without auto-corrections
        corr, errs, notes, mat = validate_and_correct_capacity(self.valid_01, self.ctx_01)
        self.assertEqual(errs, [])
        self.assertEqual(notes, [])
        self.assertFalse(mat)

        # 2. Minor unambiguous cap breach ($58 vs cap $55 -> +$3 trim <= $10 and <= 15%) -> auto-trimmed cleanly
        d_minor = copy.deepcopy(self.valid_01)
        d_minor["allocations"][0]["allocation_usd"] = 58.0  # ad_12@scope_110 cap is $55
        d_minor["unallocated_budget_usd"] = 12.0
        corr2, errs2, notes2, mat2 = validate_and_correct_capacity(d_minor, self.ctx_01, allow_auto_correct=True)
        self.assertEqual(errs2, [])
        self.assertFalse(mat2)
        self.assertEqual(len(notes2), 1)
        self.assertEqual(corr2["allocations"][0]["allocation_usd"], 55.0)
        self.assertEqual(corr2["unallocated_budget_usd"], 15.0)
        self.assertEqual(validate_budget(corr2, 180.0), [])

        # 3. Material cap breach ($100 vs cap $55 -> +$45) -> requires regeneration, NO silent trim!
        d_mat = copy.deepcopy(self.valid_01)
        d_mat["allocations"][0]["allocation_usd"] = 100.0
        d_mat["unallocated_budget_usd"] = -30.0
        _, errs3, notes3, mat3 = validate_and_correct_capacity(d_mat, self.ctx_01, allow_auto_correct=True)
        self.assertTrue(mat3)
        self.assertTrue(len(errs3) >= 1)
        self.assertEqual(notes3, [])

    def test_secondary_hard_constraint_and_objective_math(self):
        # 1. Valid net_value case (case_12)
        rep12 = validate_agent_decision(self.valid_12, self.ctx_12)
        self.assertTrue(rep12.valid, msg=rep12.all_errors)

        # 2. Funding ad_13@scope_110 in case_01 (seven_day_uninstall_rate = 12% > 10% limit) must FAIL secondary
        d_sec = copy.deepcopy(self.valid_01)
        d_sec["allocations"][0]["ad_variant_id"] = "ad_13"
        sec_errs, _ = validate_objective_and_secondary(d_sec, self.ctx_01)
        self.assertTrue(any("violated" in e.lower() for e in sec_errs))

        # 3. Wrong numeric objective calculation in decision_metrics
        d_math = copy.deepcopy(self.valid_12)
        d_math["decision_metrics"][0]["primary"]["value"] = 999.0
        _, obj_errs = validate_objective_and_secondary(d_math, self.ctx_12)
        self.assertTrue(any("contradicts" in e.lower() for e in obj_errs))

    def test_evidence_and_negative_cases(self):
        # 1. Fabricated evidence source_id
        d_fab = copy.deepcopy(self.valid_01)
        d_fab["evidence_refs"].append({"source_id": "fake-report_999", "detail": "invented"})
        ev_errs, _, _ = validate_evidence(d_fab, self.ctx_01)
        self.assertTrue(any("invalid/unverified" in e.lower() for e in ev_errs))

        # 2. Temporal violation (post-as_of report injected if exists in DB)
        if self.ctx_01.future_source_ids:
            fut_id = sorted(self.ctx_01.future_source_ids)[0]
            d_fut = copy.deepcopy(self.valid_01)
            d_fut["evidence_refs"].append({"source_id": fut_id, "detail": "future leak"})
            ev_fut, _, _ = validate_evidence(d_fut, self.ctx_01)
            self.assertTrue(any("after `as_of`" in e.lower() or "temporal" in e.lower() for e in ev_fut))

        # 3. Semantic contradiction (alloc > 0 but rationale claims $0)
        d_contra = copy.deepcopy(self.valid_01)
        d_contra["rationale"] = "We allocated $0 and left the entire budget unallocated."
        _, sem_errs, _ = validate_evidence(d_contra, self.ctx_01)
        self.assertTrue(any("contradiction" in e.lower() for e in sem_errs))

        # 4. Invalid status & missing required field in schema validator
        d_bad_schema = copy.deepcopy(self.valid_01)
        d_bad_schema["decision_metrics"][0]["primary"]["status"] = "magic_status"
        del d_bad_schema["rationale"]
        sch_errs = validate_schema(d_bad_schema, "case_01")
        self.assertTrue(any("rationale" in e for e in sch_errs))
        self.assertTrue(any("status" in e for e in sch_errs))

    def test_empty_allocations_and_zero_outcomes_rules(self):
        # Empty allocations allowed cleanly when rationale/evidence supports unallocating (case_13)
        rep13 = validate_agent_decision(self.valid_13, self.ctx_13)
        self.assertTrue(rep13.valid, msg=rep13.all_errors)

        # Numeric cost_per_outcome when confirmed_outcomes == 0 must fail
        # Pick any case/pair with 0 or pending outcomes
        ctx_04 = build_case_verification_context("case_04", include_samples=True)
        for (aid, sid), pt in ctx_04.pair_truth.items():
            if pt.confirmed_outcomes == 0 or pt.has_pending_outcome:
                d_zero = copy.deepcopy(self.valid_01)
                d_zero["case_id"] = "case_04"
                d_zero["decision_metrics"] = [{
                    "ad_variant_id": aid,
                    "scope": {"scope_id": sid},
                    "spend_usd": pt.spend_usd,
                    "qualifying_outcomes": 0 if pt.confirmed_outcomes == 0 else None,
                    "primary": {"name": "cost_per_outcome", "value": 0.0, "unit": "USD", "status": "confirmed"},
                    "secondary": {"name": ctx_04.secondary_metric, "value": None, "unit": "percent", "status": "unavailable", "operator": "<=", "limit": ctx_04.secondary_limit_pct, "meets_limit": None},
                }]
                _, obj_errs = validate_objective_and_secondary(d_zero, ctx_04)
                self.assertTrue(len(obj_errs) >= 1)
                break

    def test_csv_validation_37_samples_and_corruptions(self):
        with open(REPO_ROOT / "dataset" / "sample_marketing_requests.csv", encoding="utf-8") as f:
            s_ids = [r["case_id"] for r in csv.DictReader(f)]
        full = validate_output_csv(REPO_ROOT / "dataset" / "sample_output.csv", s_ids, include_samples=True)
        self.assertTrue(full["valid"], msg=full["row_errors"])
        self.assertEqual(full["validated_rows"], 37)

        # Test corrupt CSV catches bad header, duplicate case, missing case, and invalid JSON
        with tempfile.TemporaryDirectory() as tmp:
            bad_csv = Path(tmp) / "bad.csv"
            with bad_csv.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["wrong_col"] + OUTPUT_CSV_COLUMNS[1:])
                row1 = [format_output_csv_row(self.valid_01)[c] for c in OUTPUT_CSV_COLUMNS]
                row2 = list(row1)
                row2[1] = "{not-valid-json"
                w.writerow(row1)
                w.writerow(row2)
            bad_res = validate_output_csv(bad_csv, ["case_01", "case_02"], include_samples=True)
            self.assertFalse(bad_res["valid"])
            self.assertTrue(bad_res["header_errors"])
            self.assertTrue(bad_res["coverage_errors"])
            self.assertIn("case_01", bad_res["row_errors"])


class ReliabilityAndIntegrationTests(unittest.TestCase):
    def test_tool_budget_tracking_and_cutoff(self):
        budget = ToolBudgetState(limit=2)
        with agent_main.dataset_connections() as conns:
            base_tools, _ = agent_main.build_agent_tools(conns=conns)
            wrapped = build_tool_budget_aware_tools(base_tools, budget)
            get_brief = next(t for t in wrapped if t.__name__ == "get_campaign_brief")
            r1 = get_brief("campaign_03")
            r2 = get_brief("campaign_01")
            r3 = get_brief("campaign_02")
            self.assertEqual(r1["_tool_budget"], {"used": 1, "remaining": 1, "limit": 2})
            self.assertEqual(r2["_tool_budget"], {"used": 2, "remaining": 0, "limit": 2})
            self.assertIn("error", r3)
            self.assertEqual(r3["_tool_budget"]["remaining"], 0)
            self.assertEqual(budget.used, 2)

    def test_integration_invalid_feedback_session_regeneration_passes(self):
        good = _sample_ground_truth_decision("case_01")
        bad = copy.deepcopy(good)
        bad["unallocated_budget_usd"] = 500.0  # Invalid budget

        client = _FakeGeminiClient(
            available_models=["models/gemini-3.5-flash-lite"],
            scripts_by_model={
                "models/gemini-3.5-flash-lite": [
                    json.dumps(bad),
                    json.dumps(good),
                ]
            },
        )
        res = run_validated_agent(
            case_id="case_01",
            context_strategy="A",
            client=client,
            primary_model="models/gemini-3.5-flash-lite",
            fallback_models=[],
            max_tool_calls=8,
            max_regenerations=2,
            retry_delay_seconds=0.0,
            include_samples=True,
        )
        self.assertEqual(res["status"], "passed")
        self.assertEqual(res["recovery"]["regeneration_attempts"], 1)
        chat = client.created_chats[0][1]
        self.assertEqual(len(chat.sent_messages), 2)
        self.assertIn("VALIDATION FAILED", chat.sent_messages[1])
        self.assertIn("Remaining tool calls in this session: 8", chat.sent_messages[1])

    def test_failure_injection_api_retry_and_model_fallback(self):
        good = _sample_ground_truth_decision("case_01")
        client = _FakeGeminiClient(
            available_models=["models/gemini-3.5-flash-lite", "models/gemini-2.5-flash"],
            scripts_by_model={
                "models/gemini-3.5-flash-lite": [
                    RuntimeError("503 UNAVAILABLE"),
                    RuntimeError("503 UNAVAILABLE"),
                    RuntimeError("503 UNAVAILABLE"),
                ],
                "models/gemini-2.5-flash": [
                    json.dumps(good),
                ],
            },
        )
        res = run_validated_agent(
            case_id="case_01",
            context_strategy="A",
            client=client,
            primary_model="models/gemini-3.5-flash-lite",
            fallback_models=["models/gemini-2.5-flash"],
            max_api_retries=2,
            retry_delay_seconds=0.0,
            include_samples=True,
        )
        self.assertEqual(res["status"], "passed")
        self.assertEqual(res["model"], "models/gemini-2.5-flash")
        self.assertEqual(len(res["recovery"]["api_retries"]), 2)
        self.assertEqual(len(res["recovery"]["model_switches"]), 1)

    def test_failure_injection_fallback_exhaustion_fails_safely(self):
        client = _FakeGeminiClient(
            available_models=["models/gemini-3.5-flash-lite", "models/gemini-2.5-flash"],
            scripts_by_model={
                "models/gemini-3.5-flash-lite": ["{bad-json", "{still-bad"],
                "models/gemini-2.5-flash": [RuntimeError("503 UNAVAILABLE"), RuntimeError("503 UNAVAILABLE")],
            },
        )
        res = run_validated_agent(
            case_id="case_01",
            context_strategy="A",
            client=client,
            primary_model="models/gemini-3.5-flash-lite",
            fallback_models=["models/gemini-2.5-flash"],
            max_api_retries=1,
            max_regenerations=1,
            retry_delay_seconds=0.0,
            include_samples=True,
        )
        self.assertEqual(res["status"], "failed")
        self.assertIsNone(res["decision"])

    def test_failure_injection_tool_error_and_evidence_unavailable_safe_unalloc(self):
        # 1. Existing tools handle invalid IDs gracefully without raising
        with agent_main.dataset_connections() as conns:
            bad_perf = agent_main.tool_get_scope_performance("scope_999999", "2026-06-05", conns=conns)
            self.assertIn("error", bad_perf)

        # 2. Empty-evidence context (simulated) allows $0 unallocated decision cleanly without inventing metrics
        ctx_empty = copy.deepcopy(build_case_verification_context("case_01", include_samples=True))
        ctx_empty.has_any_valid_evidence = False
        d_empty = _sample_ground_truth_decision("case_01")
        d_empty["allocations"] = []
        d_empty["unallocated_budget_usd"] = 180.0
        d_empty["decision_metrics"] = []
        d_empty["comparisons"] = []
        d_empty["evidence_refs"] = [{"source_id": "case_01", "detail": "Required evidence unavailable as of cutoff."}]
        d_empty["rationale"] = "Evidence unavailable as of cutoff; entire $180 budget left unallocated."
        rep_empty = validate_agent_decision(d_empty, ctx_empty)
        self.assertTrue(rep_empty.valid, msg=rep_empty.all_errors)

    def test_negative_missing_or_pending_represented_as_zero_rejected(self):
        ctx_04 = build_case_verification_context("case_04", include_samples=True)
        pending_pair = next(
            ((a, s), pt) for (a, s), pt in ctx_04.pair_truth.items()
            if pt.has_pending_outcome or pt.secondary_status == "pending"
        )
        (aid, sid), pt = pending_pair
        d_bad = _sample_ground_truth_decision("case_04")
        d_bad["decision_metrics"] = [{
            "ad_variant_id": aid,
            "scope": {"scope_id": sid},
            "spend_usd": pt.spend_usd,
            "qualifying_outcomes": 0,
            "primary": {"name": "cost_per_outcome", "value": 0, "unit": "USD", "status": "confirmed"},
            "secondary": {
                "name": ctx_04.secondary_metric,
                "value": 0,
                "unit": "percent",
                "status": "confirmed",
                "operator": ctx_04.secondary_operator,
                "limit": ctx_04.secondary_limit_pct,
                "meets_limit": True,
            },
        }]
        rep = validate_agent_decision(d_bad, ctx_04)
        self.assertFalse(rep.valid)
        self.assertTrue(len(rep.all_errors) >= 1)

    def test_regression_existing_agent_functions_untouched(self):
        # Original retrieval, tool builders, parser, and evaluator still work identically
        req = agent_main.get_marketing_request("case_01", include_samples=True)
        self.assertEqual(req["campaign_id"], "campaign_03")
        with agent_main.dataset_connections() as conns:
            tools, _ = agent_main.build_agent_tools(conns=conns)
            self.assertEqual(len(tools), 8)
            good = _sample_ground_truth_decision("case_01")
            audit = agent_main.evaluate_strategy_run("case_01", {"decision": good}, conns)
            self.assertTrue(audit["passed_all_constraints"])

    def test_request_parsing_valid_ambiguous_and_missing(self):
        # 1. Existing case_id parses cleanly
        parsed = agent_main.parse_and_validate_request("case_01", include_samples=True)
        self.assertEqual(parsed["case_id"], "case_01")
        self.assertGreater(parsed["budget_usd"], 0)
        self.assertIn(parsed["objective"], agent_main.PERMITTED_OBJECTIVES)

        # 2. Dict payload parses deterministically and flags missing/invalid fields
        valid_dict = dict(parsed)
        re_parsed = agent_main.parse_and_validate_request(valid_dict)
        self.assertEqual(re_parsed["case_id"], "case_01")

        bad_missing = {"case_id": "custom_x", "campaign_id": "campaign_03"}
        with self.assertRaises(ValueError):
            agent_main.parse_and_validate_request(bad_missing)

        bad_obj = dict(parsed, objective="unknown_metric")
        with self.assertRaises(ValueError):
            agent_main.parse_and_validate_request(bad_obj)

        # 3. Ambiguous or non-existent string input must fail explicitly rather than guessing
        with self.assertRaises(ValueError):
            agent_main.parse_and_validate_request("please allocate budget for some campaign maybe case_01")

    def test_approach_a_prompt_contents_temporal_limits_and_no_ml(self):
        with agent_main.dataset_connections() as conns:
            bundle = agent_main.retrieve_case_evidence(
                "case_04", conns=conns, include_samples=True, include_peers=True
            )
            as_of = bundle["request"]["as_of"]
            for lim in bundle["ad_limits"]:
                if lim.get("reported_on"):
                    self.assertLessEqual(lim["reported_on"], as_of)
                if lim.get("effective_on"):
                    self.assertLessEqual(lim["effective_on"], as_of)

            prompt = agent_main.build_approach_a_prompt(bundle)
            self.assertIn("APPROACH_A_FULL_INITIAL_CONTEXT", prompt)
            self.assertIn("campaign_ads", prompt)
            self.assertIn("peer_ads_benchmarks_only", prompt)
            self.assertIn("peer_evidence_up_to_as_of", prompt)
            self.assertIn("eligible_scopes", prompt)
            self.assertIn("ineligible_scopes", prompt)
            self.assertIn("required_json_schema", prompt)
            lower_prompt = prompt.lower()
            for forbidden in ("ml_prediction", "histgradient", "random_forest", "code/ml"):
                self.assertNotIn(forbidden, lower_prompt)

    def test_analyze_case_with_tools_production_flow_schema_and_ml_isolation(self):
        good = _sample_ground_truth_decision("case_01")
        bad = copy.deepcopy(good)
        bad["unallocated_budget_usd"] = 999.0  # triggers session regeneration

        observed_tool_calls: list[dict] = []

        def _hook(msg, cfg):
            # Confirm all 8 tools remain bound in production Approach A and can be called
            if len(observed_tool_calls) == 0 and cfg and getattr(cfg, "tools", None):
                brief_tool = next(t for t in cfg.tools if t.__name__ == "get_campaign_brief")
                observed_tool_calls.append(brief_tool("campaign_03"))

        client = _FakeGeminiClient(
            available_models=["models/gemini-3.5-flash-lite"],
            scripts_by_model={
                "models/gemini-3.5-flash-lite": [
                    json.dumps(bad),
                    json.dumps(good),
                ]
            },
            on_send_hook=_hook,
        )
        res = agent_main.analyze_case_with_tools(
            "case_01",
            client=client,
            model="models/gemini-3.5-flash-lite",
            fallback_models=[],
            max_tool_calls=8,
            max_regenerations=2,
            include_samples=True,
        )
        self.assertEqual(res["status"], "passed")
        self.assertEqual(res["context_strategy"], "A")
        self.assertEqual(res["recovery"]["regeneration_attempts"], 1)
        self.assertEqual(len(res["recovery"]["raw_responses"]), 2)
        self.assertIsNotNone(res.get("raw_text"))
        self.assertEqual(len(observed_tool_calls), 1)
        self.assertEqual(observed_tool_calls[0]["campaign_id"], "campaign_03")
        self.assertEqual(res["tool_budget"]["used"], 1)

        # Verify initial prompt really used Approach A and preserved exact 10 output keys
        sent0 = client.created_chats[0][1].sent_messages[0]
        self.assertIn("APPROACH_A_FULL_INITIAL_CONTEXT", sent0)
        expected_keys = {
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
        }
        self.assertTrue(expected_keys.issubset(set(res["decision"].keys())))

        # Verify ML modules are never imported or triggered by the production path
        for mod_name in list(sys.modules):
            self.assertFalse(mod_name == "ml" or mod_name.startswith("ml."))

    def test_negative_and_boundary_extensions(self):
        # 1. Negative allocation & missing top-level 'allocations' schema bug guard
        d_neg = _sample_ground_truth_decision("case_01")
        d_neg["allocations"][0]["allocation_usd"] = -1.0
        self.assertTrue(len(validate_schema(d_neg, expected_case_id="case_01")) >= 1)
        self.assertTrue(len(validate_budget(d_neg, self.ctx_01_budget() if hasattr(self, "ctx_01_budget") else 180.0)) >= 1)

        errs_missing = validate_schema({"case_id": "case_01"}, expected_case_id="case_01")
        self.assertTrue(any("allocations" in e for e in errs_missing))

        # 2. Zero remaining capacity rejection (case_01 / any scope limit=0 simulated)
        ctx_zero = copy.deepcopy(build_case_verification_context("case_01", include_samples=True))
        first_pair = next(iter(ctx_zero.allowlist_pairs))
        ctx_zero.pair_truth[first_pair].effective_spend_cap_usd = 0.0
        d_cap0 = _sample_ground_truth_decision("case_01")
        d_cap0["allocations"] = [{"ad_variant_id": first_pair[0], "scope": {"scope_id": first_pair[1]}, "allocation_usd": 10.0}]
        d_cap0["unallocated_budget_usd"] = ctx_zero.budget_usd - 10.0
        _, cap_errs, _, _ = validate_and_correct_capacity(d_cap0, ctx_zero, allow_auto_correct=True)
        self.assertTrue(len(cap_errs) >= 1)

        # 3. Exact cutoff boundary (reported_on == as_of included; reported_on == as_of + 1 day excluded)
        with agent_main.dataset_connections() as conns:
            req01 = agent_main.get_marketing_request("case_01", include_samples=True)
            scopes = [s["scope_id"] for s in agent_main.get_scopes_for_case(conns["case_scopes"], "case_01")]
            ads = [a["ad_id"] for a in agent_main.get_ads_for_campaign(conns["ads"], req01["campaign_id"], include_peers=False)]
            delivs_on_cutoff = agent_main.get_deliveries(conns["delivery_report"], ads, scopes, as_of=req01["as_of"])
            for d in delivs_on_cutoff:
                self.assertLessEqual(d["delivery_date"], req01["as_of"])


class StorageAndResumabilityTests(unittest.TestCase):
    @staticmethod
    def _make_sequential_client(available_models, chat_scripts, probe_responses=None):
        """Mock client whose chats.create pops per-chat scripts and supports models.generate_content probes."""
        scripts = list(chat_scripts)
        probes = list(probe_responses if probe_responses is not None else ['{"ok": true}'])
        created = []

        def _gen_probe(model=None, contents=None, config=None):
            nxt = probes.pop(0) if probes else '{"ok": true}'
            if isinstance(nxt, Exception):
                raise nxt
            return SimpleNamespace(
                text=nxt,
                usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=5, total_token_count=15),
            )

        class _Chats:
            def create(self, model, config=None):
                s = scripts.pop(0) if scripts else []
                chat = _FakeChat(s)
                created.append((model, chat))
                return chat

        return SimpleNamespace(
            created_chats=created,
            models=SimpleNamespace(
                list=lambda: [SimpleNamespace(name=m, supported_actions=["generateContent"]) for m in available_models],
                generate_content=_gen_probe,
            ),
            chats=_Chats(),
        )

    def test_atomic_storage_complete_fields_and_no_overwrite_valid_with_failure(self):
        from storage import CaseExecutionStore

        with tempfile.TemporaryDirectory() as tmp:
            store = CaseExecutionStore(run_dir=Path(tmp))
            orig = agent_main.get_marketing_request("case_01", include_samples=True)
            norm = agent_main.parse_and_validate_request(orig, include_samples=True)
            good = _sample_ground_truth_decision("case_01")

            pass_res = {
                "status": "passed",
                "model": "models/gemini-3.5-flash-lite",
                "context_strategy": "A",
                "initial_response": json.dumps(good),
                "decision": good,
                "validation_report": {"valid": True, "warnings": [], "auto_corrections": []},
                "tool_budget": {"limit": 16, "used": 1, "remaining": 15},
                "tool_trace": [{"tool": "get_campaign_brief", "args": {"campaign_id": "campaign_03"}, "has_error": False, "result": {"campaign_id": "campaign_03"}}],
                "usage": {"agent_turns": 1, "combined_input_tokens": 100, "combined_output_tokens": 50, "combined_total_tokens": 150},
                "recovery": {
                    "regeneration_attempts": 0,
                    "api_retries": [],
                    "validation_history": [{"round": 0, "valid": True}],
                    "last_errors": [],
                    "session_messages": [{"role": "user", "round": 0}],
                    "raw_responses": [{"round": 0, "raw_text": json.dumps(good)}],
                },
            }
            saved = store.save_case_result(orig, norm, pass_res, expected_case_ids=["case_01"])
            for req_field in (
                "case_id", "original_request", "normalized_request", "context_strategy",
                "model", "initial_response", "tool_calls", "tool_results", "validation_results",
                "validation_errors", "regeneration_attempts", "api_retries", "final_decision",
                "failure_reason", "execution_status", "timestamps",
            ):
                self.assertIn(req_field, saved)
            self.assertEqual(saved["execution_status"], "completed")
            self.assertEqual(len(saved["tool_results"]), 1)

            # Attempt to overwrite a valid completed record with a failed run MUST NOT clobber final_decision
            fail_res = {
                "status": "failed",
                "model": "models/gemini-3.5-flash-lite",
                "error": "API failure: 503 UNAVAILABLE",
                "recovery": {"last_errors": ["503 UNAVAILABLE"], "regeneration_attempts": 0, "api_retries": []},
            }
            protected = store.save_case_result(orig, norm, fail_res, expected_case_ids=["case_01"])
            self.assertEqual(protected["execution_status"], "completed")
            self.assertIsNotNone(protected["final_decision"])
            self.assertEqual(len(protected.get("superseded_failed_attempts", [])), 1)

    def test_resumable_runner_checkpoint_corruption_retry_failed_and_csv_export(self):
        from storage import CaseExecutionStore, run_production_workload

        sample_reqs = [
            agent_main.get_marketing_request(cid, include_samples=True)
            for cid in ("case_01", "case_02", "case_03")
        ]
        g1 = json.dumps(_sample_ground_truth_decision("case_01"))
        g2 = json.dumps(_sample_ground_truth_decision("case_02"))
        g3 = json.dumps(_sample_ground_truth_decision("case_03"))

        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            out_csv = Path(tmp) / "out.csv"

            # Phase 1: case_01 passes, case_02 fails due to bad JSON + timeout, case_03 passes
            client1 = self._make_sequential_client(
                ["models/gemini-3.5-flash-lite"],
                [
                    [g1],
                    ["{bad", RuntimeError("DeadlineExceeded: Request timed out.")],
                    [g3],
                ],
            )
            res1 = run_production_workload(
                run_dir=run_dir,
                output_csv_path=out_csv,
                client=client1,
                primary_model="models/gemini-3.5-flash-lite",
                fallback_models=[],
                max_api_retries=0,
                max_regenerations=1,
                retry_delay_seconds=0.0,
                requests_override=sample_reqs,
                include_samples=True,
            )
            self.assertEqual(res1["checkpoint"]["counts"], {"completed": 2, "failed": 1, "pending": 0})
            self.assertEqual(res1["csv_export"]["exported_completed_rows"], 2)

            # Corrupt checkpoint_state.json -> verify quarantine + clean rebuild without data loss
            store = CaseExecutionStore(run_dir=run_dir)
            store.checkpoint_path.write_text("{CORRUPT_JSON!!!", encoding="utf-8")
            repaired = store.load_or_repair_checkpoint(["case_01", "case_02", "case_03"])
            self.assertEqual(repaired["counts"], {"completed": 2, "failed": 1, "pending": 0})
            self.assertTrue(any(store.corrupted_dir.iterdir()))

            # Phase 2: Resume with retry_failed=True -> ONLY case_02 reruns (with prior restart context note)
            client2 = self._make_sequential_client(["models/gemini-3.5-flash-lite"], [[g2]])
            res2 = run_production_workload(
                run_dir=run_dir,
                output_csv_path=out_csv,
                retry_failed=True,
                client=client2,
                primary_model="models/gemini-3.5-flash-lite",
                fallback_models=[],
                max_api_retries=0,
                max_regenerations=1,
                retry_delay_seconds=0.0,
                requests_override=sample_reqs,
                include_samples=True,
            )
            self.assertEqual(res2["attempted_in_this_call"], 1)
            self.assertEqual(len(client2.created_chats), 1)
            self.assertIn("POST-RESTART EXECUTION CONTEXT", client2.created_chats[0][1].sent_messages[0])
            self.assertEqual(res2["checkpoint"]["counts"], {"completed": 3, "failed": 0, "pending": 0})
            self.assertEqual(res2["csv_export"]["exported_completed_rows"], 3)
            self.assertTrue(res2["csv_export"]["csv_validation"]["valid"])

            # Phase 3: Repeated execution idempotency -> 0 LLM calls made
            client3 = self._make_sequential_client(["models/gemini-3.5-flash-lite"], [])
            res3 = run_production_workload(
                run_dir=run_dir,
                output_csv_path=out_csv,
                client=client3,
                primary_model="models/gemini-3.5-flash-lite",
                fallback_models=[],
                requests_override=sample_reqs,
                include_samples=True,
            )
            self.assertEqual(res3["attempted_in_this_call"], 0)
            self.assertEqual(len(client3.created_chats), 0)

    def test_probe_halt_on_503_and_daily_quota_exhaustion(self):
        from storage import run_production_workload

        reqs = [agent_main.get_marketing_request("case_01", include_samples=True)]
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Live probe hits 503 UNAVAILABLE -> halts before queueing cases & preserves pending state
            client_503 = self._make_sequential_client(
                ["models/gemini-3.5-flash-lite"], [],
                probe_responses=[RuntimeError("503 UNAVAILABLE")],
            )
            res_503 = run_production_workload(
                run_dir=Path(tmp) / "r503",
                output_csv_path=Path(tmp) / "o503.csv",
                client=client_503,
                primary_model="models/gemini-3.5-flash-lite",
                requests_override=reqs,
                include_samples=True,
            )
            self.assertFalse(res_503["probe"]["available"])
            self.assertEqual(res_503["probe"]["error_category"], "transient_service_unavailable")
            self.assertEqual(res_503["attempted_in_this_call"], 0)
            self.assertEqual(res_503["checkpoint"]["counts"], {"completed": 0, "failed": 0, "pending": 1})

            # 2. Live probe hits 429 PerDay -> distinguishes quota_exhausted cleanly
            client_429 = self._make_sequential_client(
                ["models/gemini-3.5-flash-lite"], [],
                probe_responses=[RuntimeError("429 RESOURCE_EXHAUSTED GenerateRequestsPerDayPerProjectPerModel")],
            )
            res_429 = run_production_workload(
                run_dir=Path(tmp) / "r429",
                output_csv_path=Path(tmp) / "o429.csv",
                client=client_429,
                primary_model="models/gemini-3.5-flash-lite",
                requests_override=reqs,
                include_samples=True,
            )
            self.assertFalse(res_429["probe"]["available"])
            self.assertEqual(res_429["probe"]["error_category"], "quota_exhausted")

    def test_official_evaluator_37_sample_regression(self):
        from evaluation.main import evaluate_regression_samples

        reg = evaluate_regression_samples()
        self.assertEqual(reg["total_cases"], 37)
        self.assertTrue(reg["csv_structural_valid"])
        self.assertEqual(reg["schema_valid_count"], 37)
        self.assertEqual(reg["constraints_valid_count"], 37)
        self.assertEqual(reg["evidence_valid_count"], 37)
        self.assertEqual(reg["objective_valid_count"], 37)
        self.assertEqual(reg["overall_pass_count"], 37)
        self.assertEqual(reg["exact_gt_agreement_count"], 37)


if __name__ == "__main__":
    unittest.main(verbosity=2)
