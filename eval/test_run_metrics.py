"""Actual evidence, explicit failure and offline rescoring regression checks."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_eval
from audit_sources import audit
from run_metrics import score_run


def legacy_snapshot():
    """Historical tool contract v1: preserve offline rescoring coverage only."""
    return {
        "limits": {"model_calls": 6, "tool_calls": 10, "total_tokens": 64000, "timeout": 120},
        "result": {
            "answer": "容器是运行实例。[来源 1]", "status": "completed", "stop_reason": "answered",
            "error_code": None,
            "sources": [{"citation_id": 1, "source_type": "web_page", "url": "https://example.com/",
                         "fetched_at": "2026-10-29T00:00:00Z", "content": "容器是运行实例。"}],
            "usage": {"model_calls": 1, "tool_calls": 1, "charged_tokens": 100,
                      "unreported_model_calls": 0, "prompt_tokens": 20, "completion_tokens": 10},
            "events": [
                {"sequence": 1, "kind": "tool_started", "elapsed_ms": 0,
                 "data": {"tool": "web_read", "arguments_summary": '{"urls":["https://example.com/"]}'}},
                {"sequence": 2, "kind": "materials_prepared", "data": {"citation_ids": [1]}},
                {"sequence": 3, "kind": "sources_updated", "data": {"citation_ids": [1]}},
                {"sequence": 4, "kind": "model_started", "elapsed_ms": 1,
                 "data": {"estimated_input_tokens": 100, "output_limit": 100}},
                {"sequence": 5, "kind": "model_finished", "data": {"prompt_tokens": 20, "completion_tokens": 10}},
                {"sequence": 6, "kind": "answer_validated", "data": {"outcome": "answered"}},
                {"sequence": 7, "kind": "run_finished", "data": {"status": "completed", "stop_reason": "answered"}},
            ],
        },
    }


def contract_v3_snapshot():
    """Minimal v5 execution using answer contract v3 and a fictional manual."""
    run_id = "fixture-run"
    text = "Atlas 服务的切换时限是 45 秒。"
    version = "2026-01-01T00:00:00Z"
    segment = {"chunk_id": 4, "position": 0, "start": 0, "end": len(text), "content": text}
    origin = {"source_type": "knowledge_base", "knowledge_base_id": 2, "document_id": 3,
              "document_version": version, "chunk_id": 4, "position": 0, "start": 0, "end": len(text)}
    source = {"citation_id": 1, "source_type": "knowledge_base", "knowledge_base_id": 2,
              "document_id": 3, "document_filename": "atlas.md", "document_updated_at": version,
              "content": text, "segments": [segment], "chunk_ids": [4]}
    evidence = {"evidence_id": "E1", "citation_id": 1, "kind": "text", "content": text}
    claim = {"scope": "source", "text": "切换时限是 45 秒。", "evidence_ids": ["E1"], "code_evidence_id": None}
    final_sources = {"selection": None, "sources": [{"citation_id": 1, "evidence": [evidence]}]}
    events = []
    calls = []

    def emit(kind, **data):
        events.append({"sequence": len(events) + 1, "elapsed_ms": len(events), "kind": kind, "data": data})

    def model_call(final):
        number = len(calls) + 1
        budget = {"estimated_input_tokens": 100, "output_limit": 100}
        usage = {"prompt_tokens": 20, "completion_tokens": 10, "provider_total_tokens": 30}
        emit("model_started", call=number, final=final, **budget,
             request_mode="strict_answer" if final else "native_tools", tool_definition_count=0 if final else 1,
             tool_choice=None if final else "required")
        emit("model_finished", call=number, **usage)
        calls.append({"call": number, "run_id": run_id, "state": "settled", "reservation": 200,
                      "phase": "final" if final else "exploration", **budget, **usage})

    model_call(final=False)
    emit("tool_started", tool="knowledge_base_search", call_key="atlas")
    emit("materials_prepared", citation_ids=[1])
    emit("sources_updated", citation_ids=[1])
    emit("evidence_catalog_prepared", evidence_ids=["E1"])
    model_call(final=True)
    emit("answer_validated", outcome="answered")
    emit("run_finished", status="completed", stop_reason="answered", exploration_stop_reason="evidence_complete")
    return {
        "version": 5, "tool_contract_version": 2, "answer_contract_version": 3,
        "scope": {"knowledge_base_ids": [2], "allow_web": False},
        "limits": {"model_calls": 6, "tool_calls": 10, "total_tokens": 64000, "timeout": 120},
        "evidence_selection": None, "final_request": [{"role": "user", "content": json.dumps(final_sources)}],
        "final_response": json.dumps({"status": "answered", "claims": [claim], "missing": []}),
        "answer_claims": [{**claim, "citation_ids": [1], "quote_owner": "program", "code": None,
                           "evidence": [{"evidence_id": "E1", "citation_id": 1, "quote": text, "origin": origin}]}],
        "result": {
            "version": 5, "answer_contract_version": 3, "run_id": run_id, "status": "completed",
            "stop_reason": "answered", "exploration_stop_reason": "evidence_complete",
            "answer": claim["text"] + "[来源 1]", "sources": [source], "web_directory": [], "events": events,
            "evidence_catalog": [{**evidence, "run_id": run_id, "origin": origin}],
            "usage": {"model_calls": 2, "tool_calls": 1, "calls": calls, "unreported_model_calls": 0,
                      "prompt_tokens": 40, "completion_tokens": 20, "settled_tokens": 60,
                      "actual_total_tokens": 60, "reserved_tokens": 0, "final_reserved_tokens": 0},
        },
    }


class RunMetricsTest(unittest.TestCase):
    def test_v3_snapshot_passes_evidence_and_ledger_checks(self):
        value = contract_v3_snapshot()
        self.assertEqual(value["answer_contract_version"], 3)
        result = score_run(value, {"allow_web": False})
        for key in ("evidence_valid", "citations_valid", "budget_valid", "sequence_valid",
                    "evidence_binding_valid", "program_claim_binding_valid", "ledger_valid", "generation_protocol_valid"):
            self.assertTrue(result[key], key)

    def test_v3_rejects_foreign_run_and_unsent_evidence(self):
        for change in ("foreign_run", "unsent"):
            with self.subTest(change=change):
                value = contract_v3_snapshot()
                if change == "foreign_run":
                    value["result"]["evidence_catalog"][0]["run_id"] = "foreign-run"
                else:
                    sent = json.loads(value["final_request"][-1]["content"])
                    sent["sources"][0]["evidence"].pop(0)
                    value["final_request"][-1]["content"] = json.dumps(sent)
                result = score_run(value, {"allow_web": False})
                self.assertFalse(result["evidence_valid"])
                self.assertFalse(result["evidence_binding_valid"])

    def test_valid_saved_evidence(self):
        result = score_run(legacy_snapshot(), {"allow_web": True})
        for key in ("evidence_valid", "citations_valid", "budget_valid", "sequence_valid"):
            self.assertTrue(result[key], key)

    def test_unused_evidence_is_not_valid(self):
        value = legacy_snapshot()
        value["result"]["events"][2]["data"]["citation_ids"] = []
        self.assertFalse(score_run(value, {"allow_web": True})["evidence_valid"])

    def test_missing_citation_and_budget_violation(self):
        value = legacy_snapshot()
        value["result"]["answer"] = "无依据的答案[来源 2]"
        value["result"]["usage"]["charged_tokens"] = 64001
        result = score_run(value, {"allow_web": True})
        self.assertFalse(result["citations_valid"])
        self.assertFalse(result["budget_valid"])

    def test_missing_snapshot_fails_source_audit_without_network(self):
        with patch("audit_sources.http_json", side_effect=AssertionError("network forbidden")):
            result = audit({"version": 6, "rows": [{"id": "failed request"}]}, "unused")
        self.assertFalse(result["all_kb_sources_match"])

    def test_online_eval_requires_password_before_reading_inputs_or_logging_in(self):
        with tempfile.TemporaryDirectory() as folder:
            acquire = run_eval.acquire_run_lock
            for environment in ({}, {"EVAL_PASSWORD": ""}, {"EVAL_PASSWORD": "  "}):
                with (
                    self.subTest(environment=environment),
                    patch.dict(run_eval.os.environ, environment, clear=True),
                    patch.object(sys, "argv", ["run_eval.py", "--dataset", str(Path(folder) / "absent.json"),
                                               "--out", str(Path(folder) / "new.json")]),
                    patch.object(run_eval, "acquire_run_lock", side_effect=lambda: acquire(Path(folder) / "lock")),
                    patch.object(run_eval, "login", side_effect=AssertionError("login forbidden")),
                    self.assertRaisesRegex(SystemExit, "EVAL_PASSWORD"),
                ):
                    run_eval.main()

    def test_rescore_never_logs_in_retrieves_or_calls_model(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "results.json"
            value = {"version": 6, "dataset": {"items": [{"id": "X", "answerable": True,
                     "allow_web": True, "must_contain": ["容器"]}]}, "baseline_summary": {}, "summary": {},
                     "rows": [{"id": "X", "run_snapshot": legacy_snapshot()}]}
            out.write_text(json.dumps(value), encoding="utf-8")
            acquire = run_eval.acquire_run_lock
            with (
                patch.dict(run_eval.os.environ, {}, clear=True),
                patch.object(sys, "argv", ["run_eval.py", "--rescore", "--out", str(out)]),
                patch.object(run_eval, "acquire_run_lock", side_effect=lambda: acquire(Path(folder) / "lock")),
                patch.object(run_eval, "http_json", side_effect=AssertionError("network forbidden")),
                patch.object(run_eval, "login", side_effect=AssertionError("login forbidden")),
            ):
                run_eval.main()
            rescored = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(rescored["summary"]["rescore"])
            self.assertEqual(rescored["rows"][0]["run_snapshot"], value["rows"][0]["run_snapshot"])


if __name__ == "__main__":
    unittest.main()
