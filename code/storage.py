"""Persistent case storage, atomic checkpointing, session history tracking & resumable runner."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from typing import Any, Sequence

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

CODE_DIR = Path(__file__).resolve().parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import main as agent_main
from validation.csv_validator import OUTPUT_CSV_COLUMNS, format_output_csv_row, validate_output_csv
from validation.ground_truth import build_case_verification_context
from validation.reliability import DEFAULT_FALLBACK_MODELS, run_validated_agent
from validation.validators import validate_agent_decision

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRODUCTION_RUN_DIR = REPO_ROOT / "logs" / "production-runs"
LOCAL_TZ = timezone(timedelta(hours=5, minutes=30))


def utc_now_iso() -> str:
    """Return current local-offset ISO-8601 timestamp without microseconds."""
    return datetime.now(LOCAL_TZ).replace(microsecond=0).isoformat()


def _atomic_write_text(path: Path, text: str) -> None:
    """Atomically write UTF-8 LF text via sibling temporary file + fsync + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace("\r\n", "\n"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def _atomic_write_json(path: Path, payload: Any) -> None:
    """Atomically serialize JSON with UTF-8 LF encoding."""
    _atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


class CaseExecutionStore:
    """Unified atomic checkpoint and case-level session storage under `run_dir`."""

    def __init__(self, run_dir: Path | None = None) -> None:
        self.run_dir = Path(run_dir) if run_dir is not None else DEFAULT_PRODUCTION_RUN_DIR
        self.cases_dir = self.run_dir / "cases"
        self.corrupted_dir = self.run_dir / "corrupted"
        self.checkpoint_path = self.run_dir / "checkpoint_state.json"
        self.cases_dir.mkdir(parents=True, exist_ok=True)

    def case_path(self, case_id: str) -> Path:
        safe_id = str(case_id).strip().replace("/", "_").replace("\\", "_")
        return self.cases_dir / f"{safe_id}.json"

    def _quarantine_corrupted_file(self, path: Path, reason: str) -> None:
        if not path.exists():
            return
        self.corrupted_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(LOCAL_TZ).strftime("%Y%m%dT%H%M%S_%f")
        dest = self.corrupted_dir / f"{path.name}.{stamp}.corrupt"
        try:
            os.replace(path, dest)
        except OSError:
            pass
        err_log = self.corrupted_dir / "quarantine.log"
        prev = err_log.read_text(encoding="utf-8") if err_log.exists() else ""
        _atomic_write_text(err_log, prev + f"[{utc_now_iso()}] quarantined={path.name} reason={reason}\n")

    def _safe_read_json(self, path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
            self._quarantine_corrupted_file(path, f"{type(exc).__name__}: {exc}")
            return None
        if not isinstance(data, dict):
            self._quarantine_corrupted_file(path, f"Expected JSON object, got {type(data).__name__}")
            return None
        return data

    def load_case(self, case_id: str) -> dict[str, Any] | None:
        data = self._safe_read_json(self.case_path(case_id))
        if data is None:
            return None
        if data.get("case_id") != case_id or data.get("execution_status") not in ("pending", "completed", "failed"):
            self._quarantine_corrupted_file(self.case_path(case_id), "Invalid case record schema/case_id")
            return None
        return data

    def save_case_result(
        self,
        original_request: dict[str, Any],
        normalized_request: dict[str, Any],
        run_result: dict[str, Any],
        started_at: str | None = None,
        expected_case_ids: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Persist a single case attempt atomically without ever overwriting a valid completed decision with a failure."""
        case_id = str(normalized_request.get("case_id") or original_request.get("case_id"))
        now = utc_now_iso()
        existing = self.load_case(case_id)
        recovery = dict(run_result.get("recovery") or {})
        raw_status = run_result.get("status")
        new_status = "completed" if raw_status == "passed" and run_result.get("decision") is not None else "failed"

        tool_trace = list(run_result.get("tool_trace") or [])
        tool_calls = [
            {
                "tool": t.get("tool"),
                "args": t.get("args"),
                "has_error": t.get("has_error", False),
            }
            for t in tool_trace
        ]
        tool_results = [
            {
                "tool": t.get("tool"),
                "args": t.get("args"),
                "result": t.get("result"),
            }
            for t in tool_trace
            if "result" in t
        ]

        # Strict protection invariant: a failed attempt MUST NEVER overwrite an existing valid completed result.
        if (
            existing is not None
            and existing.get("execution_status") == "completed"
            and existing.get("final_decision") is not None
            and new_status != "completed"
        ):
            superseded = list(existing.get("superseded_failed_attempts") or [])
            superseded.append(
                {
                    "timestamp": now,
                    "model": run_result.get("model"),
                    "failure_reason": run_result.get("error") or "Unknown failure",
                    "api_retries": recovery.get("api_retries") or [],
                    "regeneration_attempts": recovery.get("regeneration_attempts", 0),
                }
            )
            existing["superseded_failed_attempts"] = superseded
            existing["timestamps"]["updated_at"] = now
            _atomic_write_json(self.case_path(case_id), existing)
            if expected_case_ids is not None:
                self.rebuild_checkpoint(expected_case_ids)
            return existing

        prior_attempts: list[dict[str, Any]] = []
        created_at = now
        if existing is not None:
            created_at = (existing.get("timestamps") or {}).get("created_at") or now
            prior_attempts = list(existing.get("prior_attempts") or [])
            if existing.get("execution_status") == "failed":
                prior_attempts.append(
                    {
                        "attempt_number": len(prior_attempts) + 1,
                        "model": existing.get("model"),
                        "failure_reason": existing.get("failure_reason"),
                        "validation_errors": existing.get("validation_errors") or [],
                        "regeneration_attempts": existing.get("regeneration_attempts", 0),
                        "api_retries_count": len(existing.get("api_retries") or []),
                        "timestamp": (existing.get("timestamps") or {}).get("updated_at"),
                    }
                )

        record: dict[str, Any] = {
            "case_id": case_id,
            "original_request": original_request,
            "normalized_request": normalized_request,
            "context_strategy": run_result.get("context_strategy") or "A",
            "model": run_result.get("model"),
            "initial_response": run_result.get("initial_response"),
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "validation_results": {
                "final_report": run_result.get("validation_report"),
                "history": recovery.get("validation_history") or [],
            },
            "validation_errors": list(recovery.get("last_errors") or []),
            "regeneration_attempts": int(recovery.get("regeneration_attempts") or 0),
            "api_retries": list(recovery.get("api_retries") or []),
            "final_decision": run_result.get("decision") if new_status == "completed" else None,
            "failure_reason": None if new_status == "completed" else (run_result.get("error") or "Failed"),
            "execution_status": new_status,
            "timestamps": {
                "created_at": created_at,
                "started_at": started_at or now,
                "updated_at": now,
                "completed_at": now if new_status == "completed" else None,
            },
            "usage": run_result.get("usage") or {},
            "session_state": {
                "in_memory_session_active": False,
                "system_instruction_sha256": recovery.get("system_instruction_sha256"),
                "tool_budget": run_result.get("tool_budget"),
                "conversation_history": {
                    "session_messages": recovery.get("session_messages") or [],
                    "raw_responses": recovery.get("raw_responses") or [],
                },
                "model_switches": recovery.get("model_switches") or [],
                "attempt_count": len(prior_attempts) + 1,
                "prior_attempts": prior_attempts,
            },
        }
        _atomic_write_json(self.case_path(case_id), record)
        if expected_case_ids is not None:
            self.rebuild_checkpoint(expected_case_ids)
        return record

    def save_request_parse_failure(
        self,
        original_request: dict[str, Any],
        error_message: str,
        expected_case_ids: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Persist an explicit request parsing/validation failure without inventing missing values."""
        case_id = str(original_request.get("case_id") or "unknown_case")
        fake_run_result = {
            "status": "failed",
            "context_strategy": "A",
            "model": None,
            "decision": None,
            "error": f"Request normalization/validation error: {error_message}",
            "recovery": {"last_errors": [error_message], "regeneration_attempts": 0, "api_retries": []},
        }
        return self.save_case_result(
            original_request=original_request,
            normalized_request={"case_id": case_id, "invalid": True},
            run_result=fake_run_result,
            expected_case_ids=expected_case_ids,
        )

    def build_restart_context_note(self, case_id: str) -> str | None:
        """Build an explicit post-restart context addendum for retrying a persisted failed case."""
        rec = self.load_case(case_id)
        if not rec or rec.get("execution_status") != "failed":
            return None
        attempts = len(rec.get("prior_attempts") or []) + 1
        val_errs = rec.get("validation_errors") or []
        summary_errs = val_errs[-2:] if val_errs else ([rec.get("failure_reason")] if rec.get("failure_reason") else [])
        return (
            "POST-RESTART EXECUTION CONTEXT (IMPORTANT): Previous process/in-memory Gemini session "
            f"for `{case_id}` terminated after attempt #{attempts} with status=`failed`. "
            "You are starting a fresh logical session replacing that closed conversation. "
            f"Prior failure summary: {json.dumps(summary_errs, ensure_ascii=False)}. "
            "Ensure you do not repeat these validation or citation issues."
        )

    def load_or_repair_checkpoint(
        self,
        expected_case_ids: Sequence[str],
    ) -> dict[str, Any]:
        """Load checkpoint_state.json if consistent, otherwise rebuild deterministically from valid case files."""
        raw = self._safe_read_json(self.checkpoint_path)
        if raw is not None and list(raw.get("expected_case_ids") or []) == list(expected_case_ids):
            return raw
        if raw is not None:
            self._quarantine_corrupted_file(self.checkpoint_path, "Mismatched expected_case_ids in checkpoint")
        return self.rebuild_checkpoint(expected_case_ids)

    def rebuild_checkpoint(
        self,
        expected_case_ids: Sequence[str],
        last_probe: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Reconstruct checkpoint_state.json deterministically from valid persisted case JSONs."""
        seen: set[str] = set()
        ordered_ids: list[str] = []
        for cid in expected_case_ids:
            if cid not in seen:
                seen.add(cid)
                ordered_ids.append(cid)

        completed_ids: list[str] = []
        failed_ids: list[str] = []
        pending_ids: list[str] = []
        total_in = 0
        total_out = 0
        total_tok = 0

        existing_ckpt = self._safe_read_json(self.checkpoint_path) if last_probe is None else None
        probe_to_keep = last_probe if last_probe is not None else (existing_ckpt or {}).get("last_probe")

        for cid in ordered_ids:
            rec = self.load_case(cid)
            if rec is None or rec.get("execution_status") == "pending":
                pending_ids.append(cid)
                continue
            u = rec.get("usage") or {}
            total_in += int(u.get("combined_input_tokens") or 0)
            total_out += int(u.get("combined_output_tokens") or 0)
            total_tok += int(u.get("combined_total_tokens") or 0)
            if rec.get("execution_status") == "completed" and rec.get("final_decision") is not None:
                completed_ids.append(cid)
            else:
                failed_ids.append(cid)

        try:
            rel_run_dir = self.run_dir.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
        except ValueError:
            rel_run_dir = str(self.run_dir)
        state: dict[str, Any] = {
            "run_dir": rel_run_dir,
            "updated_at": utc_now_iso(),
            "expected_count": len(ordered_ids),
            "expected_case_ids": ordered_ids,
            "counts": {
                "completed": len(completed_ids),
                "failed": len(failed_ids),
                "pending": len(pending_ids),
            },
            "completed_case_ids": completed_ids,
            "failed_case_ids": failed_ids,
            "pending_case_ids": pending_ids,
            "token_totals": {
                "combined_input_tokens": total_in,
                "combined_output_tokens": total_out,
                "combined_total_tokens": total_tok,
            },
            "last_probe": probe_to_keep,
        }
        _atomic_write_json(self.checkpoint_path, state)
        return state

    def get_run_queue(
        self,
        expected_case_ids: Sequence[str],
        retry_failed: bool = False,
    ) -> list[str]:
        """Return deduplicated ordered case_ids to run next (skipping all completed cases)."""
        state = self.load_or_repair_checkpoint(expected_case_ids)
        completed_set = set(state["completed_case_ids"])
        queue: list[str] = []
        seen: set[str] = set()
        target_list = list(state["pending_case_ids"]) + (list(state["failed_case_ids"]) if retry_failed else [])
        for cid in expected_case_ids:
            if cid in seen or cid in completed_set:
                continue
            if cid in target_list:
                seen.add(cid)
                queue.append(cid)
        return queue

    def reconstruct_output_csv(
        self,
        output_path: Path,
        expected_case_ids: Sequence[str],
        conns: dict[str, sqlite3.Connection] | None = None,
        include_samples: bool = False,
    ) -> dict[str, Any]:
        """Reconstruct `output.csv` strictly from persisted, independently validated completed cases.

        Never fabricates or fills uncompleted/failed rows. Always emits the exact header.
        """
        state = self.load_or_repair_checkpoint(expected_case_ids)
        completed_set = set(state["completed_case_ids"])
        ordered_completed = [cid for cid in expected_case_ids if cid in completed_set]

        def _export(active_conns: dict[str, sqlite3.Connection]) -> dict[str, Any]:
            validated_rows: list[dict[str, Any]] = []
            revalidation_failures: dict[str, list[str]] = {}
            for cid in ordered_completed:
                rec = self.load_case(cid)
                dec = (rec or {}).get("final_decision")
                if not isinstance(dec, dict):
                    revalidation_failures[cid] = ["Persisted decision missing."]
                    continue
                ctx = build_case_verification_context(cid, conns=active_conns, include_samples=include_samples)
                rep = validate_agent_decision(dec, ctx=ctx, allow_auto_correct=False)
                if not rep.valid or rep.normalized_decision is None:
                    revalidation_failures[cid] = rep.all_errors
                    continue
                validated_rows.append(format_output_csv_row(rep.normalized_decision))

            lines_buf: list[str] = []
            output_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_fd, tmp_name = tempfile.mkstemp(prefix=f".{output_path.name}.", suffix=".tmp", dir=str(output_path.parent))
            tmp_p = Path(tmp_name)
            try:
                with os.fdopen(tmp_fd, "w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=OUTPUT_CSV_COLUMNS)
                    writer.writeheader()
                    for row in validated_rows:
                        writer.writerow(row)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_p, output_path)
            except Exception:
                if tmp_p.exists():
                    tmp_p.unlink()
                raise

            exported_ids = [r["case_id"] for r in validated_rows]
            csv_report: dict[str, Any] = {}
            if exported_ids:
                csv_report = validate_output_csv(
                    csv_path=output_path,
                    expected_case_ids=exported_ids,
                    conns=active_conns,
                    include_samples=include_samples,
                )
            else:
                with output_path.open("r", encoding="utf-8", newline="") as f:
                    header = next(csv.reader(f), [])
                csv_report = {
                    "valid": header == OUTPUT_CSV_COLUMNS,
                    "file_exists": True,
                    "header_errors": [] if header == OUTPUT_CSV_COLUMNS else [f"Bad header: {header}"],
                    "coverage_errors": [],
                    "row_errors": {},
                    "validated_rows": 0,
                    "failed_rows_count": 0,
                }

            return {
                "output_csv_path": str(output_path),
                "expected_total_cases": len(expected_case_ids),
                "exported_completed_rows": len(exported_ids),
                "is_full_500_complete": len(exported_ids) == len(expected_case_ids) and len(expected_case_ids) == 500,
                "revalidation_failures": revalidation_failures,
                "csv_validation": csv_report,
            }

        if conns is not None:
            return _export(conns)
        with agent_main.dataset_connections() as managed:
            return _export(managed)


def classify_probe_error(exc: Exception) -> str:
    """Distinguish transient service outage (503) from quota exhaustion (429/PerDay) vs config errors."""
    msg = str(exc).lower()
    if "perday" in msg or "requests per day" in msg or "quota" in msg or "429" in msg or "resource_exhausted" in msg:
        return "quota_exhausted"
    if any(tok in msg for tok in ("503", "504", "500", "unavailable", "deadline_exceeded", "timeout", "timed out")):
        return "transient_service_unavailable"
    if "api_key" in msg or "api key" in msg or "401" in msg or "403" in msg or "permission" in msg:
        return "auth_or_config_error"
    return "api_error"


def probe_live_gemini_api(
    client: Any = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Execute ONE minimal live Gemini request to check actual availability without wasting quota."""
    checked_at = utc_now_iso()
    try:
        active_client = client
        if active_client is None:
            api_key = agent_main.load_gemini_api_key()
            active_client = genai.Client(
                api_key=api_key,
                http_options=genai_types.HttpOptions(timeout=30000),
            )
        selected_model = model if model is not None else agent_main.select_free_tier_gemini_model(active_client)
        resp = active_client.models.generate_content(
            model=selected_model,
            contents='Reply with valid JSON: {"ok": true}',
            config=genai_types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
            ),
        )
        um = getattr(resp, "usage_metadata", None)
        return {
            "available": True,
            "checked_at": checked_at,
            "model": selected_model,
            "error_category": None,
            "error": None,
            "usage": {
                "input_tokens": int(getattr(um, "prompt_token_count", 0) or 0) if um else 0,
                "output_tokens": int(getattr(um, "candidates_token_count", 0) or 0) if um else 0,
                "total_tokens": int(getattr(um, "total_token_count", 0) or 0) if um else 0,
            },
        }
    except Exception as exc:
        classified = agent_main._classify_api_error(exc)
        return {
            "available": False,
            "checked_at": checked_at,
            "model": model,
            "error_category": classify_probe_error(classified),
            "error": f"{type(classified).__name__}: {classified}",
            "usage": None,
        }


def run_production_workload(
    run_dir: Path | None = None,
    output_csv_path: Path | None = None,
    limit: int | None = None,
    retry_failed: bool = False,
    export_only: bool = False,
    client: Any = None,
    primary_model: str | None = None,
    fallback_models: Sequence[str] | None = DEFAULT_FALLBACK_MODELS,
    max_tool_calls: int = 16,
    max_api_retries: int = 2,
    max_regenerations: int = 2,
    retry_delay_seconds: float | None = None,
    max_consecutive_api_failures: int = 3,
    requests_override: Sequence[dict[str, Any]] | None = None,
    include_samples: bool = False,
    skip_live_probe: bool = False,
    target_case_ids: Sequence[str] | None = None,
    retry_api_failures_only: bool = False,
) -> dict[str, Any]:
    """Run resumable Approach A + validation across scored requests, respecting API limits & checkpoints."""
    store = CaseExecutionStore(run_dir=run_dir)
    dest_csv = Path(output_csv_path) if output_csv_path is not None else (REPO_ROOT / "outputs" / "output.csv")
    requests = list(requests_override) if requests_override is not None else agent_main.load_marketing_requests()
    expected_ids = [r["case_id"] for r in requests]
    req_by_id = {r["case_id"]: r for r in requests}

    checkpoint = store.load_or_repair_checkpoint(expected_ids)
    raw_queue = [] if export_only else store.get_run_queue(expected_ids, retry_failed=retry_failed)
    if target_case_ids is not None:
        target_set = set(target_case_ids)
        raw_queue = [cid for cid in raw_queue if cid in target_set]
    if retry_failed and retry_api_failures_only:
        failed_set = set(checkpoint.get("failed_case_ids") or [])
        filtered_queue: list[str] = []
        for cid in raw_queue:
            if cid in failed_set:
                frec = store.load_case(cid)
                reason = str((frec or {}).get("failure_reason") or "").lower()
                if not any(tok in reason for tok in ("api failure", "quota", "429", "503", "504", "500", "unavailable", "timeout", "deadline_exceeded")):
                    continue
            filtered_queue.append(cid)
        raw_queue = filtered_queue
    queue = raw_queue
    if limit is not None and limit >= 0:
        queue = queue[:limit]

    probe_result: dict[str, Any] | None = None
    halted_reason: str | None = None
    attempted_in_call = 0
    attempted_details: list[dict[str, Any]] = []
    consecutive_api_failures = 0

    if queue and not export_only:
        if not skip_live_probe:
            probe_result = probe_live_gemini_api(client=client, model=primary_model)
            store.rebuild_checkpoint(expected_ids, last_probe=probe_result)
            if not probe_result["available"]:
                halted_reason = f"Live probe unavailable ({probe_result['error_category']}): {probe_result['error']}"
                queue = []

        if queue:
            with agent_main.dataset_connections() as conns:
                for cid in queue:
                    orig_req = req_by_id[cid]
                    started_at = utc_now_iso()
                    try:
                        norm_req = agent_main.parse_and_validate_request(orig_req, include_samples=include_samples)
                    except (ValueError, KeyError, TypeError) as exc:
                        store.save_request_parse_failure(orig_req, str(exc), expected_case_ids=expected_ids)
                        attempted_in_call += 1
                        continue

                    prior_note = store.build_restart_context_note(cid)
                    run_res = run_validated_agent(
                        case_id=norm_req["case_id"],
                        context_strategy="A",
                        client=client,
                        primary_model=primary_model,
                        fallback_models=fallback_models,
                        max_tool_calls=max_tool_calls,
                        max_api_retries=max_api_retries,
                        max_regenerations=max_regenerations,
                        retry_delay_seconds=retry_delay_seconds,
                        allow_auto_correct_capacity=True,
                        include_samples=include_samples,
                        conns=conns,
                        prior_execution_note=prior_note,
                    )
                    persisted_rec = store.save_case_result(
                        original_request=orig_req,
                        normalized_request=norm_req,
                        run_result=run_res,
                        started_at=started_at,
                        expected_case_ids=expected_ids,
                    )
                    attempted_in_call += 1
                    attempted_details.append(
                        {
                            "case_id": cid,
                            "status": persisted_rec["execution_status"],
                            "model": persisted_rec.get("model"),
                            "regeneration_attempts": persisted_rec.get("regeneration_attempts", 0),
                            "api_retries": len(persisted_rec.get("api_retries") or []),
                            "tool_calls": len(persisted_rec.get("tool_calls") or []),
                            "usage": persisted_rec.get("usage") or {},
                            "failure_reason": persisted_rec.get("failure_reason"),
                        }
                    )

                    if run_res["status"] == "failed" and str(run_res.get("error") or "").startswith("API failure"):
                        consecutive_api_failures += 1
                        err_text = str(run_res.get("error") or "").lower()
                        if "perday" in err_text or "requests per day" in err_text:
                            halted_reason = f"Halted cleanly on daily quota exhaustion during `{cid}`."
                            break
                        if consecutive_api_failures >= max_consecutive_api_failures:
                            halted_reason = (
                                f"Halted cleanly after {consecutive_api_failures} consecutive API failures "
                                f"(last on `{cid}`): {run_res.get('error')}"
                            )
                            break
                    else:
                        consecutive_api_failures = 0

    final_checkpoint = store.rebuild_checkpoint(expected_ids)
    export_summary = store.reconstruct_output_csv(
        output_path=dest_csv,
        expected_case_ids=expected_ids,
        include_samples=include_samples,
    )
    return {
        "run_dir": str(store.run_dir),
        "probe": probe_result,
        "halted_reason": halted_reason,
        "attempted_in_this_call": attempted_in_call,
        "attempted_details": attempted_details,
        "checkpoint": final_checkpoint,
        "csv_export": export_summary,
    }
