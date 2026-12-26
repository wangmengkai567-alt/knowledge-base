"""Run the real bounded loop and ToolModel with deterministic tool/model responses."""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.openapi.schemas.rag import RAGQueryRequest
from internal.biz.answer_run import RunLimits
from internal.biz.entity import ChatResult, Chunk, RetrievalResult
from internal.biz.materials import AnswerSource, MaterialSegment
from internal.biz.rag import RAGBiz
from internal.biz.token_budget import InputBudget, TokenLimits
from internal.biz.tool_model import ToolModel
from internal.biz.tool_types import ToolCall, ToolResult
from internal.biz.tools import ReadOnlyToolExecutor
from internal.data.answer_runs import LocalAnswerRunStore
from internal.data.chunker.recursive import RecursiveCharacterChunker
from internal.data.token_counter import TOKENIZER_REF, ModelTokenCounter
from internal.prompt.base import PromptTemplate
from internal.server.http import HTTPServer
from internal.service.rag import RAGService
from pkg.errors.base import LLMError

_COUNTER = ModelTokenCounter(str(Path(__file__).resolve().parents[1] / "resources/qwen38-flash"),
                             model="qwen3.8-flash", tokenizer_ref=TOKENIZER_REF)

def make_budget(input_limit=16000):
    limits = TokenLimits(input_limit=input_limit, tool_result_max_tokens=min(3000, input_limit),
                         page_tokens=min(2000, input_limit), summary_tokens=min(512, input_limit),
                         preview_tokens=min(64, input_limit))
    return InputBudget("qwen3.8-flash", _COUNTER, _COUNTER.render_request, TOKENIZER_REF, limits)


class Prompts:
    def get_template(self, name):
        return PromptTemplate(name, "JSON answer using sources", "{{ query }}", ["query"])


def action(call_id="c1", query="topic"):
    return ChatResult(content="", model="qwen3.8-flash", prompt_tokens=20, completion_tokens=10,
                      total_tokens=30, tool_calls=[ToolCall(call_id, "knowledge_base_search", json.dumps({"query": query}))],
                      finish_reason="tool_calls")


class LLM:
    supports_native_tools = True

    def __init__(self, responses, answer):
        self.responses = iter(responses)
        self.answer = answer
        self.calls = []
        self.tools = []
        self.waiting = asyncio.Event()
        self.closed = False

    async def generate_with_tools(self, messages, tools, *, tool_choice, max_tokens, temperature=None):
        self.calls.append((messages, {"tool_choice": tool_choice, "max_tokens": max_tokens, "temperature": temperature}))
        self.tools.append(tools)
        value = next(self.responses)
        if value == "wait":
            self.waiting.set()
            try:
                await asyncio.Event().wait()
            finally:
                self.closed = True
        if isinstance(value, Exception):
            raise value
        return value

    async def generate_answer(self, messages, *, response_format, max_tokens, temperature=None):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def finish_action(outcome, citation_ids, call_id="done"):
    return ChatResult(
        "", "qwen3.8-flash", prompt_tokens=20, completion_tokens=10, total_tokens=30,
        tool_calls=[ToolCall(call_id, "finish_research", json.dumps(
            {"outcome": outcome, "citation_ids": citation_ids},
        ))], finish_reason="tool_calls",
    )


def grounded_answer(status, claims=(), missing=()):
    return ChatResult(
        json.dumps({"status": status, "claims": list(claims), "missing": list(missing)}, ensure_ascii=False),
        "qwen3.8-flash", prompt_tokens=20, completion_tokens=10, total_tokens=30, finish_reason="stop",
    )


def research_setup(actions, answer, *, contents=("启动顺序：先加载配置，再连接存储。",), limits=None, timeout=30):
    budget = make_budget()
    chunker = RecursiveCharacterChunker(256, 32)
    documents, chunks_by_document, hits = {}, {}, []
    for number, content in enumerate(contents, 1):
        version = datetime(2026, 11, 2, tzinfo=UTC) + timedelta(hours=number)
        documents[number] = SimpleNamespace(
            id=number, knowledge_base_id=1, parsed_content=content, updated_at=version, created_at=version,
            stages={name: {"status": "completed"} for name in ("parse", "chunk", "vector", "keyword")},
        )
        chunks = [Chunk(number * 100 + pos, number, pos, text)
                  for pos, text in enumerate(chunker.chunk(content))]
        chunks_by_document[number] = chunks
        hits.extend(RetrievalResult(
            chunk.id, 0.9, chunk.content, chunk.position, number, f"startup-v{number}.md", 1, version,
            score_type="rerank", score_method="fixed",
        ) for chunk in chunks)
    retrieval = SimpleNamespace(retrieve_many=AsyncMock(return_value=hits))
    executor = ReadOnlyToolExecutor(
        retrieval, SimpleNamespace(get_by_id=AsyncMock(return_value=SimpleNamespace(owner_id=1))),
        SimpleNamespace(list_by_document=AsyncMock(side_effect=chunks_by_document.__getitem__)),
        SimpleNamespace(), budget,
        document_repo=SimpleNamespace(get_by_id=AsyncMock(side_effect=documents.get)), chunker=chunker,
    )
    sessions = []
    create_session = executor.create_session

    async def record_session(*args, **kwargs):
        session = await create_session(*args, **kwargs)
        sessions.append(session)
        return session

    executor.create_session = AsyncMock(side_effect=record_session)
    executor.execute = AsyncMock(wraps=executor.execute)
    executor.validate_sources = AsyncMock(wraps=executor.validate_sources)
    llm = LLM(actions, answer)
    generate_answer = llm.generate_answer

    async def checked_answer(messages, **kwargs):
        assert sessions[0].finished, "最终生成开始前必须关闭取证工具会话"
        return await generate_answer(messages, **kwargs)

    llm.generate_answer = AsyncMock(side_effect=checked_answer)
    biz = RAGBiz(ToolModel(executor, llm, budget, model_timeout=timeout), Prompts(), budget, limits=limits)
    return biz, llm, executor, retrieval, sessions


def followup(query, *, gap="核实启动步骤", based_on=(), call_id="more"):
    args = {"query": query, "gap": gap, "based_on": list(based_on), "top_k": 5}
    return replace(action(), tool_calls=[ToolCall(call_id, "knowledge_base_search", json.dumps(args))])


def review(ids, *, missing=()):
    args = {"outcome": "insufficient" if missing else "answered", "citation_ids": ids, "missing": list(missing)}
    return replace(action(), tool_calls=[ToolCall("done", "finish_research", json.dumps(args))])


class BoundedRunTest(unittest.IsolatedAsyncioTestCase):
    """联网模式由模型决定第一次工具调用，所有工具和模型均为离线替身。"""

    async def query(self, biz, **kwargs):
        return await biz.query(query="启动顺序？", knowledge_base_ids=[1], user_id=1, allow_web=True, **kwargs)

    async def test_exploration_requires_tools_and_final_generation_has_no_tools(self):
        biz, llm, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("insufficient", [])],
            grounded_answer("insufficient", missing=["启动依据"]), contents=(),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "insufficient")
        self.assertEqual([kwargs["tool_choice"] for _, kwargs in llm.calls], ["required", "required"])
        self.assertTrue(all(tools for tools in llm.tools))
        self.assertTrue(all(sum(m["role"] == "system" for m in messages) == 1 for messages, _ in llm.calls))
        llm.generate_answer.assert_awaited_once()
        self.assertEqual(set(llm.generate_answer.await_args.kwargs), {"response_format", "max_tokens", "temperature"})

    def test_kb_tool_context_omits_internal_index_metadata(self):
        material = AnswerSource(1, 3, "note.md", 1, [MaterialSegment(11, 0, 0, 5, "abcde")], [])
        payload = json.loads(ToolResult("c1", "knowledge_base_search", "success", [material]).to_message()["content"])
        self.assertEqual(payload["sources"][0]["content"], material.content)
        self.assertNotIn("segments", payload["sources"][0])
        self.assertNotIn("retrieval_hits", payload["sources"][0])

    async def test_nonempty_material_can_still_be_insufficient_without_forced_retry(self):
        biz, llm, executor, retrieval, _ = research_setup(
            [action(query="启动顺序"), finish_action("insufficient", [1])],
            grounded_answer("insufficient", claims=[{
                "text": "启动时先加载配置。", "evidence_ids": ["E1"], "code_evidence_id": None,
            }], missing=["加载配置后的启动步骤"]), contents=("启动顺序：先加载配置。",),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "insufficient")
        self.assertEqual(run.exploration_stop_reason, "evidence_insufficient")
        self.assertEqual(run.evidence_selection, {"outcome": "insufficient", "citation_ids": [1]})
        self.assertIn("先加载配置", run.answer)
        self.assertIn("加载配置后的启动步骤", run.answer)
        self.assertEqual([call.args[0].name for call in executor.execute.await_args_list],
                         ["knowledge_base_search", "finish_research"])
        retrieval.retrieve_many.assert_awaited_once()
        llm.generate_answer.assert_awaited_once()
        self.assertEqual(run.usage.model_calls, 3)

    async def test_empty_result_is_insufficient_not_tool_failure(self):
        biz, llm, executor, retrieval, _ = research_setup(
            [action(query="启动顺序"), finish_action("insufficient", [])],
            grounded_answer("insufficient", missing=["启动顺序的原文依据"]), contents=(),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "insufficient")
        self.assertEqual(run.exploration_stop_reason, "evidence_insufficient")
        self.assertEqual(run.evidence_selection, {"outcome": "insufficient", "citation_ids": []})
        self.assertEqual(run.sources, [])
        self.assertIn("启动顺序的原文依据", run.answer)
        self.assertTrue(all(not result.errors for result in run.tool_results))
        self.assertEqual(executor.execute.await_count, 2)
        retrieval.retrieve_many.assert_awaited_once()
        llm.generate_answer.assert_awaited_once()

    async def test_valid_citation_matches_actual_sent_material(self):
        content = "启动顺序：先加载配置，再连接存储。"
        biz, llm, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("answered", [1])],
            grounded_answer("answered", claims=[{
                "text": content, "evidence_ids": ["E1"], "code_evidence_id": None,
            }]), contents=(content,),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.exploration_stop_reason, "evidence_complete")
        self.assertEqual(run.evidence_selection, {"outcome": "answered", "citation_ids": [1]})
        self.assertEqual(llm.generate_answer.await_args.args[0], run.final_request)
        sent = json.loads(run.final_request[-1]["content"])
        self.assertEqual(sent["sources"][0]["evidence"][0]["content"], content)
        self.assertEqual(run.answer_claims[0]["evidence"][0]["quote"], content)
        self.assertEqual(run.answer_claims[0]["evidence"][0]["citation_id"], 1)
        self.assertEqual(run.evidence_catalog[0].origin["chunk_id"], 100)
        self.assertEqual(run.usage.actual_total_tokens, 90)
        self.assertEqual(run.usage.unreported_model_calls, 0)

    async def test_materials_leave_room_for_followup_tool_history(self):
        content = "启动顺序：\n" + "".join(f"启动步骤 {index}：加载配置后连接存储。\n" for index in range(120))
        biz, llm, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("answered", [1])],
            grounded_answer("answered", claims=[{
                "text": "启动步骤会加载配置并连接存储。", "evidence_ids": ["E1"],
                "code_evidence_id": None,
            }]), contents=(content,),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.exploration_stop_reason, "evidence_complete")
        self.assertEqual(len(llm.calls), 2)
        self.assertTrue(run.evidence_catalog)
        for (messages, kwargs), tools in zip(llm.calls, llm.tools, strict=True):
            size = biz._budget.estimate(messages, tools, [])
            self.assertLessEqual(size, biz._budget.input_ceiling(kwargs["max_tokens"]))
        final_calls = [entry for entry in run.usage.calls if entry.phase == "final"]
        self.assertEqual(len(final_calls), 1)
        self.assertLessEqual(final_calls[0].estimated_input_tokens, biz._budget.input_limit)

    async def test_unbroken_prose_is_budgeted_through_tools_and_final_request(self):
        content = "A" * 10000 + " memory_limit 512MB " + "B" * 10000
        biz, llm, _, _, _ = research_setup(
            [action(query="memory_limit"), finish_action("answered", [1])],
            grounded_answer("answered", claims=[{
                "text": "内存限制为512MB。", "evidence_ids": ["E1"], "code_evidence_id": None,
            }]), contents=(content,),
        )
        generate_answer = llm.generate_answer.side_effect

        async def select_matching_evidence(messages, **kwargs):
            response = await generate_answer(messages, **kwargs)
            entries = json.loads(messages[-1]["content"])["sources"][0]["evidence"]
            entry = next(entry for entry in entries if "memory_limit 512MB" in entry["content"])
            payload = json.loads(response.content)
            payload["claims"][0]["evidence_ids"] = [entry["evidence_id"]]
            return replace(response, content=json.dumps(payload, ensure_ascii=False))

        llm.generate_answer.side_effect = select_matching_evidence
        run = await biz.query(query="memory_limit?", knowledge_base_ids=[1], user_id=1, allow_web=True)
        self.assertEqual(run.status, "completed")
        self.assertTrue(run.sources[0].truncated)
        fragment = next(entry for entry in run.evidence_catalog if "memory_limit 512MB" in entry.content)
        chunks = await biz._model.executor._materials._chunk_repo.list_by_document(1)
        by_id = {chunk.id: chunk.content for chunk in chunks}
        original = by_id[fragment.origin["chunk_id"]]
        self.assertEqual(original[fragment.origin["start"]:fragment.origin["end"]], fragment.content)
        self.assertTrue(any(part.end - part.start < len(by_id[part.chunk_id]) for part in run.sources[0].segments))
        self.assertEqual(run.answer_claims[0]["evidence"][0]["quote"], fragment.content)
        self.assertTrue(all(call.estimated_input_tokens <= biz._budget.input_limit for call in run.usage.calls))
        self.assertEqual(run.usage.model_calls, 3)
        llm.generate_answer.assert_awaited_once()

    async def test_full_context_is_repacked_before_followup_tool_metadata(self):
        content = ("```text\nmemory_limit 512MB\n```\n" * 150) + "memory_limit " + "A" * 10000
        biz, llm, executor, retrieval, _ = research_setup(
            [action(query="memory_limit"), action("c2", "memory_limit second source"), finish_action("answered", [1])],
            grounded_answer("answered", claims=[{
                "text": "内存限制为512MB。", "evidence_ids": ["E1"], "code_evidence_id": None,
            }]), contents=(content,),
        )
        run = await biz.query(query="memory_limit?", knowledge_base_ids=[1], user_id=1, allow_web=True)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.exploration_stop_reason, "evidence_complete")
        self.assertEqual(retrieval.retrieve_many.await_count, 2)
        self.assertEqual([call.args[0].name for call in executor.execute.await_args_list],
                         ["knowledge_base_search", "knowledge_base_search", "finish_research"])
        self.assertEqual(run.usage.model_calls, 4)
        self.assertTrue(all(call.estimated_input_tokens <= biz._budget.input_limit for call in run.usage.calls))
        llm.generate_answer.assert_awaited_once()

    async def test_oversized_code_reports_material_budget_instead_of_dependency_error(self):
        content = "```text\n" + "A" * 20000 + "\n```\n"
        biz, llm, _, _, _ = research_setup(
            [action(query="代码")], grounded_answer("insufficient", missing=["代码原文"]), contents=(content,),
        )
        run = await biz.query(query="代码", knowledge_base_ids=[1], user_id=1, allow_web=True)
        self.assertEqual(run.error_code, "TOOL_RESULT_TOO_LARGE")
        self.assertIn("代码块", run.tool_results[0].errors[0].message)
        self.assertEqual(run.usage.model_calls, 1)
        llm.generate_answer.assert_not_awaited()
        self.assertEqual(run.sources, [])

    async def test_conflicting_versions_keep_separate_sources(self):
        # 两份分别存储的版本文档；同一文档的过期切片不能冒充当前版本。
        old = "启动顺序：先加载配置，再连接存储。"
        current = "启动顺序：先连接存储，再加载配置。"
        biz, llm, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("answered", [1, 2])],
            grounded_answer("answered", claims=[
                {"text": old, "evidence_ids": ["E1"], "code_evidence_id": None},
                {"text": current, "evidence_ids": ["E2"], "code_evidence_id": None},
                {"text": "两份版本资料描述的启动顺序不同。",
                 "evidence_ids": ["E1", "E2"], "code_evidence_id": None},
            ]), contents=(old, current),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.evidence_selection["citation_ids"], [1, 2])
        self.assertEqual([source.citation_id for source in run.sources], [1, 2])
        self.assertEqual([source.content for source in run.sources], [old, current])
        self.assertNotEqual(run.sources[0].document_id, run.sources[1].document_id)
        self.assertNotEqual(run.sources[0].document_updated_at, run.sources[1].document_updated_at)
        self.assertEqual([run.answer_claims[i]["evidence"][0]["quote"] for i in range(2)], [old, current])
        llm.generate_answer.assert_awaited_once()

    async def test_invalid_citation_never_published(self):
        biz, llm, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("answered", [1])],
            grounded_answer("answered", claims=[{
                "text": "编造结论。", "evidence_ids": ["E9999"], "code_evidence_id": None,
            }]),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "invalid_answer")
        self.assertEqual(run.error_code, "INVALID_EVIDENCE_ID")
        self.assertEqual(run.answer, "")
        self.assertNotIn("answer_validated", [event.kind for event in run.events])
        llm.generate_answer.assert_awaited_once()
        self.assertEqual(run.usage.model_calls, 3)

    async def test_tool_failure_stops_without_another_model_or_tool(self):
        biz, llm, executor, retrieval, _ = research_setup(
            [action(query="启动顺序")], grounded_answer("insufficient", missing=["启动依据"]),
        )
        retrieval.retrieve_many.side_effect = LLMError(reason="EMBEDDING_ERROR", message="offline")
        run = await self.query(biz)
        self.assertEqual(run.status, "tool_failed")
        self.assertEqual(run.error_code, "TOOL_DEPENDENCY_FAILED")
        self.assertEqual((len(llm.calls), executor.execute.await_count), (1, 1))
        llm.generate_answer.assert_not_awaited()

    async def test_repeat_query_with_different_call_id_is_not_executed_again(self):
        biz, llm, executor, retrieval, sessions = research_setup(
            [action(query="启动顺序"), action("c2", " 启动顺序 ")],
            grounded_answer("answered", claims=[{
                "text": "启动时先加载配置。", "evidence_ids": ["E1"], "code_evidence_id": None,
            }]),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.exploration_stop_reason, "repeated_call")
        self.assertIsNone(run.evidence_selection)
        self.assertEqual(executor.execute.await_count, 1)
        retrieval.retrieve_many.assert_awaited_once()
        llm.generate_answer.assert_awaited_once()
        self.assertTrue(sessions[0].finished)

    async def test_program_limits_close_research_before_final_answer(self):
        for limits, reason in ((RunLimits(model_calls=2), "model_call_limit"),
                               (RunLimits(tool_calls=1), "tool_call_limit")):
            with self.subTest(reason=reason):
                biz, llm, executor, retrieval, sessions = research_setup(
                    [action(query="启动顺序")], grounded_answer("answered", claims=[{
                        "text": "启动时先加载配置。", "evidence_ids": ["E1"],
                        "code_evidence_id": None,
                    }]), limits=limits,
                )
                run = await self.query(biz)
                self.assertEqual(run.status, "completed")
                self.assertEqual(run.exploration_stop_reason, reason)
                self.assertIsNone(run.evidence_selection)
                self.assertTrue(sessions[0].finished)
                self.assertEqual(executor.execute.await_count, 1)
                llm.generate_answer.assert_awaited_once()
                blocked = await executor.execute(ToolCall("late", "knowledge_base_search", '{"query":"late"}'), sessions[0])
                self.assertEqual(blocked.errors[0].code, "RUN_STOPPED")
                retrieval.retrieve_many.assert_awaited_once()
                self.assertEqual(run.usage.model_calls, 2)

    async def test_finish_research_requires_prior_evidence_action(self):
        biz, llm, _, retrieval, sessions = research_setup(
            [finish_action("insufficient", [])], grounded_answer("insufficient", missing=["启动依据"]),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "tool_failed")
        self.assertEqual(run.error_code, "EVIDENCE_SELECTION_INVALID")
        self.assertFalse(sessions[0].finished)
        retrieval.retrieve_many.assert_not_awaited()
        llm.generate_answer.assert_not_awaited()

    async def test_finish_research_rejects_unsent_citations(self):
        biz, llm, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("answered", [99])], grounded_answer("answered"),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "tool_failed")
        self.assertEqual(run.error_code, "EVIDENCE_SELECTION_INVALID")
        self.assertIsNone(run.evidence_selection)
        llm.generate_answer.assert_not_awaited()

    async def test_final_answer_must_match_finish_research_outcome(self):
        biz, llm, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("insufficient", [1])],
            grounded_answer("answered", claims=[{
                "text": "启动时先加载配置。", "evidence_ids": ["E1"], "code_evidence_id": None,
            }]),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "invalid_answer")
        self.assertEqual(run.error_code, "EVIDENCE_SELECTION_MISMATCH")
        self.assertEqual(run.answer, "")
        llm.generate_answer.assert_awaited_once()

    async def test_exploration_answer_cannot_skip_finish_research(self):
        answer = grounded_answer("answered", claims=[{
            "text": "启动时先加载配置。", "evidence_ids": ["E1"], "code_evidence_id": None,
        }])
        biz, llm, _, _, _ = research_setup([action(query="启动顺序"), answer], answer)
        run = await self.query(biz)
        self.assertEqual(run.status, "model_failed")
        self.assertEqual(run.error_code, "REQUIRED_TOOL_CALL_MISSING")
        self.assertEqual(run.answer, "")
        llm.generate_answer.assert_not_awaited()

    async def test_finish_research_selection_limits_final_catalog(self):
        for evidence_id, status in (("E1", "completed"), ("E2", "invalid_answer")):
            with self.subTest(evidence_id=evidence_id):
                biz, llm, _, _, _ = research_setup(
                    [action(query="启动顺序"), finish_action("answered", [2])],
                    grounded_answer("answered", claims=[{
                        "text": "启动时先连接存储。", "evidence_ids": [evidence_id],
                        "code_evidence_id": None,
                    }]), contents=("启动顺序：先加载配置。", "启动顺序：先连接存储。"),
                )
                run = await self.query(biz)
                self.assertEqual(run.status, status)
                self.assertEqual([(item.evidence_id, item.citation_id) for item in run.evidence_catalog], [("E1", 2)])
                self.assertEqual(run.evidence_catalog[0].origin["document_id"], 2)
                sent = json.loads(run.final_request[-1]["content"])
                self.assertEqual([source["citation_id"] for source in sent["sources"]], [2])
                llm.generate_answer.assert_awaited_once()
                if status == "invalid_answer":
                    self.assertEqual(run.error_code, "INVALID_EVIDENCE_ID")
                    self.assertEqual(run.answer, "")

    def test_model_call_budget_requires_research_and_final_generation(self):
        for count in (0, 1, 7, 2.5, True):
            with (
                self.subTest(model_calls=count),
                self.assertRaisesRegex(ValueError, "模型调用总次数必须为 2 到 6 次"),
            ):
                RunLimits(model_calls=count)
        for count in range(2, 7):
            with self.subTest(model_calls=count):
                self.assertEqual(RunLimits(model_calls=count).model_calls, count)
        self.assertEqual(RunLimits().model_calls, 6)

    def budget_run(self, limits, *, has_evidence=True, unexpected_tool=False):
        content = "启动顺序：先加载配置，再连接存储。"
        response = grounded_answer(
            "answered" if has_evidence else "insufficient", claims=[{
                "text": content, "evidence_ids": ["E1"], "code_evidence_id": None,
            }] if has_evidence else [], missing=[] if has_evidence else ["启动顺序的原文依据"],
        )
        return research_setup(
            [action(query="启动顺序")], action("c2", "new query") if unexpected_tool else response,
            contents=(content,) if has_evidence else (), limits=limits,
        )

    async def test_last_model_call_cannot_start_new_tools(self):
        biz, llm, executor, _, _ = self.budget_run(RunLimits(model_calls=2))
        run = await self.query(biz)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.exploration_stop_reason, "model_call_limit")
        self.assertEqual(run.usage.model_calls, 2)
        self.assertEqual(len(llm.calls), 1)
        self.assertEqual(executor.execute.await_count, 1)
        llm.generate_answer.assert_awaited_once()
        self.assertEqual(set(llm.generate_answer.await_args.kwargs), {"response_format", "max_tokens", "temperature"})
        self.assertIn("先加载配置", run.answer)
        self.assertEqual(run.answer_claims[0]["evidence_ids"], ["E1"])
        self.assertEqual(run.usage.actual_total_tokens, 60)
        self.assertEqual(run.usage.unreported_model_calls, 0)
        self.assertEqual([call.phase for call in run.usage.calls], ["exploration", "final"])
        self.assertEqual(executor.validate_sources.await_count, 2)

    async def test_last_model_call_explains_missing_evidence(self):
        biz, llm, executor, _, _ = self.budget_run(RunLimits(model_calls=2), has_evidence=False)
        run = await self.query(biz)
        self.assertEqual(run.status, "budget_exhausted")
        self.assertEqual(run.stop_reason, "model_call_limit")
        self.assertEqual(run.usage.model_calls, 2)
        self.assertEqual(executor.execute.await_count, 1)
        llm.generate_answer.assert_awaited_once()
        self.assertIn("启动顺序的原文依据", run.answer)
        self.assertEqual(json.loads(run.final_response)["status"], "insufficient")
        self.assertEqual(run.sources, [])

    async def test_final_model_tool_call_is_rejected_without_execution(self):
        biz, llm, executor, _, _ = self.budget_run(RunLimits(model_calls=2), unexpected_tool=True)
        run = await self.query(biz)
        self.assertEqual(run.status, "model_failed")
        self.assertEqual(run.error_code, "INVALID_TOOL_RESPONSE")
        self.assertEqual(run.stop_reason, "unexpected_tool_call")
        self.assertEqual(run.usage.model_calls, 2)
        self.assertEqual(executor.execute.await_count, 1)
        llm.generate_answer.assert_awaited_once()
        self.assertEqual(run.answer, "")

    async def test_tool_limit_reserves_final_answer_and_stops_tools(self):
        biz, llm, executor, _, _ = self.budget_run(RunLimits(tool_calls=1))
        run = await self.query(biz)
        self.assertEqual(run.status, "completed")
        self.assertEqual(run.exploration_stop_reason, "tool_call_limit")
        self.assertEqual(run.usage.model_calls, 2)
        self.assertEqual(executor.execute.await_count, 1)
        llm.generate_answer.assert_awaited_once()
        self.assertIn("先加载配置", run.answer)

    async def test_input_over_budget_does_not_start_model(self):
        biz, llm, executor, _, _ = research_setup([], grounded_answer("insufficient", missing=["启动依据"]))
        run = await biz.query(query="甲" * 16000, knowledge_base_ids=[1], user_id=1, allow_web=True)
        self.assertEqual(run.status, "budget_exhausted")
        self.assertEqual(llm.calls, [])
        executor.execute.assert_not_awaited()

    async def test_model_failure_is_explicit(self):
        biz, llm, _, _, _ = research_setup(
            [LLMError(reason="LLM_DEPENDENCY_ERROR", message="offline")],
            grounded_answer("insufficient", missing=["启动依据"]),
        )
        run = await self.query(biz)
        self.assertEqual(run.status, "model_failed")
        self.assertEqual(run.answer, "")
        self.assertEqual(len(llm.calls), 1)

    async def test_obsolete_answer_payloads_are_rejected_without_repair(self):
        payloads = [
            {"status": "answered", "answer": "旧答案[来源 1]"},
            {"status": "answered", "claims": [{"scope": "source", "text": "启动时先加载配置。",
             "evidence": [{"citation_id": 1, "quote": "先加载配置"}], "code": None}], "missing": []},
        ]
        for payload in payloads:
            with self.subTest(payload=payload):
                response = ChatResult(json.dumps(payload, ensure_ascii=False), "qwen3.8-flash",
                                      prompt_tokens=20, completion_tokens=10, total_tokens=30, finish_reason="stop")
                biz, llm, _, _, _ = research_setup([action(query="启动顺序"), finish_action("answered", [1])], response)
                run = await self.query(biz)
                self.assertEqual(run.status, "invalid_answer")
                self.assertEqual(run.error_code, "INVALID_ANSWER")
                self.assertEqual(run.answer, "")
                self.assertEqual(run.usage.model_calls, 3)
                llm.generate_answer.assert_awaited_once()

    async def test_internal_provider_error_is_not_model_failure_and_logs_safe_stack(self):
        biz, _, _, _, _ = research_setup(
            [AttributeError("private-test-marker")], grounded_answer("insufficient", missing=["启动依据"]),
        )
        with patch("internal.biz.rag.logger") as log:
            run = await self.query(biz)
        self.assertEqual(run.status, "internal_error")
        self.assertEqual(run.error_code, "RUN_INTERNAL_ERROR")
        self.assertIsNone(run.usage.actual_total_tokens)
        self.assertEqual(run.usage.unreported_model_calls, 1)
        details = log.error.call_args.kwargs
        self.assertEqual(details["exception_type"], "AttributeError")
        self.assertTrue(details["stack"])
        self.assertNotIn("private-test-marker", json.dumps(details))
        self.assertNotIn("exc_info", details)

    async def test_internal_tool_error_is_not_dependency_failure(self):
        biz, llm, executor, _, _ = research_setup(
            [action(query="启动顺序")], grounded_answer("insufficient", missing=["启动依据"]),
        )
        executor._materials = SimpleNamespace()  # 复现内部接口缺失，检索供应商本身正常返回。
        with patch("internal.biz.rag.logger"):
            run = await self.query(biz)
        self.assertEqual(run.status, "internal_error")
        self.assertEqual(run.error_code, "RUN_INTERNAL_ERROR")
        self.assertEqual(run.usage.actual_total_tokens, 30)
        self.assertEqual(run.usage.unreported_model_calls, 0)
        llm.generate_answer.assert_not_awaited()

    async def test_stream_storage_error_uses_current_protocol_without_private_message(self):
        biz, _, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("insufficient", [])],
            grounded_answer("insufficient", missing=["启动依据"]), contents=(),
        )
        with tempfile.TemporaryDirectory() as folder:
            store = LocalAnswerRunStore(Path(folder))
            store.save = Mock(side_effect=OSError("private-test-marker"))
            service = RAGService(biz, store)
            server = HTTPServer(None, None, None, None, rag_service=service,
                                knowledge_base_service=SimpleNamespace(get_knowledge_base=AsyncMock()))
            route = next(route for route in server._rag_router().routes if route.path.endswith("/stream"))
            request = Request({"type": "http", "state": {"user_id": 1}})
            with (
                patch("internal.server.http.logger") as log,
                patch("internal.service.rag.structlog.get_logger"),
            ):
                response = await route.endpoint(1, RAGQueryRequest(query="启动顺序", allow_web=True), request)
                frames = [frame async for frame in response.body_iterator]
            self.assertEqual(frames[-1], "data: [DONE]\n\n")
            payload = json.loads(frames[-2].removeprefix("data: "))
            self.assertEqual((payload["version"], payload["tool_contract_version"], payload["answer_contract_version"]), (6, 3, 4))
            self.assertEqual(payload["error_code"], "RUN_STREAM_FAILED")
            self.assertNotIn("private-test-marker", "".join(frames))
            details = log.error.call_args.kwargs
            self.assertEqual(details["exception_type"], "OSError")
            self.assertNotIn("private-test-marker", json.dumps(details))

    async def test_timeout_closes_waiting_model_and_stops(self):
        biz, llm, executor, _, _ = research_setup(["wait"], grounded_answer("insufficient", missing=["启动依据"]), timeout=0.01)
        run = await self.query(biz)
        self.assertEqual(run.status, "timeout")
        self.assertTrue(llm.closed)
        executor.execute.assert_not_awaited()

    async def test_cancel_signal_closes_model_and_records_terminal(self):
        biz, llm, executor, _, _ = research_setup(["wait"], grounded_answer("insufficient", missing=["启动依据"]))
        cancelled = asyncio.Event()
        task = asyncio.create_task(self.query(biz, cancelled=cancelled))
        await llm.waiting.wait()
        cancelled.set()
        run = await task
        self.assertEqual(run.status, "cancelled")
        self.assertEqual(run.events[-1].kind, "run_finished")
        self.assertTrue(llm.closed)
        executor.execute.assert_not_awaited()

    async def assert_saved_stream(self, biz, status):
        with tempfile.TemporaryDirectory() as folder:
            service = RAGService(biz, LocalAnswerRunStore(Path(folder)))
            events = [e async for e in service.query_stream(query="启动顺序？", knowledge_base_ids=[1], user_id=1, allow_web=True)]
            result = events[-1]
            self.assertEqual(result["status"], status)
            self.assertEqual(result["answer_contract_version"], 4)
            self.assertTrue(all((e["version"], e["tool_contract_version"], e["answer_contract_version"]) == (6, 3, 4) for e in events))
            saved = json.loads(next(Path(folder).glob("user-1/*.json")).read_text(encoding="utf-8"))
            self.assertEqual(saved["result"], {k: v for k, v in result.items() if k != "type"})
            self.assertTrue(all(e["run_id"] == result["run_id"] for e in events))
            self.assertEqual([e["sequence"] for e in events[:-1]], list(range(1, len(events))))
            if status == "internal_error":
                self.assertEqual(result["error_code"], "RUN_INTERNAL_ERROR")
                self.assertEqual(result["usage"]["actual_total_tokens"], 30)

    async def test_sse_and_saved_result_are_the_same_run(self):
        biz, _, _, _, _ = research_setup(
            [action(query="启动顺序"), finish_action("insufficient", [])],
            grounded_answer("insufficient", missing=["启动依据"]), contents=(),
        )
        await self.assert_saved_stream(biz, "insufficient")

    async def test_internal_error_sse_is_saved_as_the_same_result(self):
        biz, _, executor, _, _ = research_setup(
            [action(query="启动顺序")], grounded_answer("insufficient", missing=["启动依据"]),
        )
        executor._materials = SimpleNamespace()
        with patch("internal.biz.rag.logger"):
            await self.assert_saved_stream(biz, "internal_error")


class KnowledgeReviewTest(unittest.IsolatedAsyncioTestCase):
    async def query(self, biz):
        return await biz.query("启动顺序？", [1], user_id=1)

    async def test_direct_answer_uses_one_review_and_one_generation(self):
        biz, llm, executor, retrieval, _ = research_setup(
            [review([1])], grounded_answer("answered", claims=[
                {"text": "先加载配置。", "evidence_ids": ["E1"], "code_evidence_id": None},
            ]), contents=("先加载配置。", "无关资料。"),
        )
        run = await self.query(biz)
        self.assertEqual((run.status, run.exploration_stop_reason), ("completed", "evidence_complete"))
        self.assertEqual([entry.phase for entry in run.usage.calls], ["exploration", "final"])
        retrieval.retrieve_many.assert_awaited_once_with("启动顺序？", (1,), 5, prioritize_parts=True)
        self.assertEqual([call.args[0].name for call in executor.execute.await_args_list],
                         ["knowledge_base_search", "finish_research"])
        messages = llm.calls[0][0]
        self.assertIn("本次禁止联网", messages[0]["content"])
        self.assertEqual([tool["function"]["name"] for tool in llm.tools[0]],
                         ["knowledge_base_search", "finish_research"])
        self.assertEqual(len(json.loads(messages[-1]["content"])["sources"]), 2)
        self.assertIn("本次禁止联网", run.final_request[0]["content"])
        self.assertNotIn("无关资料", str(run.final_request))
        self.assertEqual([source.citation_id for source in run.sources], [1])
        llm.generate_answer.assert_awaited_once()

    async def test_query_and_sse_use_first_result_to_find_second_document_and_save_review(self):
        question = "蓝桥项目使用的预案要求多久切换？"
        for stream in (False, True):
            with self.subTest(stream=stream), tempfile.TemporaryDirectory() as folder:
                biz, llm, _, retrieval, _ = research_setup(
                    [followup("R17 切换时限", gap="预案规定的时限", based_on=[1]), review([1, 2])],
                    grounded_answer("answered", claims=[
                        {"text": "蓝桥按 R17 预案在 45 秒内切换。", "evidence_ids": ["E1", "E2"],
                         "code_evidence_id": None},
                    ]), contents=("蓝桥采用 R17 预案。", "R17 要求 45 秒内切换。"),
                )
                first, second = retrieval.retrieve_many.return_value
                retrieval.retrieve_many.side_effect = [[first], [second]]
                server = HTTPServer(None, None, None, None,
                                    rag_service=RAGService(biz, LocalAnswerRunStore(Path(folder))),
                                    knowledge_base_service=SimpleNamespace(get_knowledge_base=AsyncMock()))
                suffix = "/query/stream" if stream else "/query"
                route = next(r for r in server._rag_router().routes if r.path.endswith(suffix))
                request = Request({"type": "http", "state": {"user_id": 1}})
                response = await route.endpoint(1, RAGQueryRequest(query=question, top_k=1), request)
                if stream:
                    frames = [frame async for frame in response.body_iterator]
                    self.assertEqual(frames[-1], "data: [DONE]\n\n")
                    packets = [json.loads(frame.removeprefix("data: ")) for frame in frames[:-1]]
                    result = packets[-1]
                    self.assertEqual(result.pop("type"), "result")
                    self.assertEqual([p["data"]["decision"] for p in packets if p.get("kind") == "knowledge_reviewed"],
                                     ["search", "answered"])
                else:
                    result = response.model_dump(mode="json")
                snapshot = json.loads(next(Path(folder).glob("user-1/*.json")).read_text(encoding="utf-8"))
                self.assertEqual(snapshot["result"], result)
                self.assertEqual(result["status"], "completed")
                self.assertEqual(result["usage"]["model_calls"], 3)
                self.assertEqual(snapshot["answer_claims"][0]["citation_ids"], [1, 2])
                self.assertEqual([c.args for c in retrieval.retrieve_many.await_args_list],
                                 [(question, (1,), 1), ("R17 切换时限", (1,), 1)])
                self.assertTrue(all(c.kwargs["rerank"] is False for c in retrieval.retrieve_many.await_args_list))
                self.assertNotIn("45 秒", str(llm.calls[0][0]))
                self.assertIn("45 秒", str(llm.calls[1][0]))
                reviews = [e["data"] for e in result["events"] if e["kind"] == "knowledge_reviewed"]
                self.assertEqual((reviews[0]["based_on"], reviews[0]["gap"]), ([1], "预案规定的时限"))
                self.assertEqual(reviews[1]["citation_ids"], [1, 2])
                self.assertEqual([r["phase"] for r in snapshot["model_requests"]],
                                 ["exploration", "exploration", "final"])

    async def test_no_new_evidence_requires_a_closing_review(self):
        biz, llm, executor, retrieval, sessions = research_setup(
            [followup("后续启动步骤"), review([], missing=["启动顺序的原文依据"])],
            grounded_answer("insufficient", missing=["启动顺序的原文依据"]), contents=(),
        )
        run = await self.query(biz)
        self.assertEqual((run.status, run.exploration_stop_reason), ("insufficient", "no_new_evidence"))
        self.assertEqual(run.evidence_selection["missing"], ["启动顺序的原文依据"])
        self.assertTrue(sessions[0].finished)
        self.assertEqual([call.args[0].name for call in executor.execute.await_args_list],
                         ["knowledge_base_search", "knowledge_base_search", "finish_research"])
        self.assertEqual(retrieval.retrieve_many.await_count, 2)
        self.assertEqual([tool["function"]["name"] for tool in llm.tools[-1]], ["finish_research"])
        self.assertEqual(run.usage.model_calls, 3)
        llm.generate_answer.assert_awaited_once()

    async def test_repeated_search_never_executes_twice(self):
        biz, llm, _, retrieval, _ = research_setup(
            [followup(" 请问启动顺序 "), review([1], missing=["启动时间"])],
            grounded_answer("insufficient", missing=["启动时间"]),
        )
        run = await self.query(biz)
        self.assertEqual((run.status, run.exploration_stop_reason), ("insufficient", "repeated_call"))
        retrieval.retrieve_many.assert_awaited_once()
        self.assertEqual([t["function"]["name"] for t in llm.tools[-1]], ["finish_research"])

    async def test_limited_budget_cannot_bypass_review(self):
        for limits in (RunLimits(tool_calls=1), RunLimits(total_tokens=3000)):
            with self.subTest(limits=limits):
                biz, llm, _, _, _ = research_setup([], grounded_answer("answered"), limits=limits)
                run = await self.query(biz)
                self.assertEqual(run.status, "budget_exhausted")
                self.assertEqual(run.usage.model_calls, 0)
                llm.generate_answer.assert_not_awaited()
        for limits in (RunLimits(model_calls=2), RunLimits(tool_calls=2)):
            with self.subTest(limits=limits):
                biz, llm, _, _, _ = research_setup(
                    [review([], missing=["启动步骤"])], grounded_answer("insufficient", missing=["启动步骤"]),
                    limits=limits, contents=(),
                )
                run = await self.query(biz)
                self.assertEqual((run.status, run.usage.model_calls), ("budget_exhausted", 2))
                self.assertEqual([t["function"]["name"] for t in llm.tools[0]], ["finish_research"])
                self.assertEqual(run.usage.final_reserved_tokens, 0)

    async def test_search_requires_valid_leads_and_may_not_use_web_or_select_foreign_evidence(self):
        web = replace(action(), tool_calls=[ToolCall("web", "web_search", '{"query":"public"}')])
        for attempt, error in ((followup("另一个问题", based_on=[99]), "EVIDENCE_SELECTION_INVALID"),
                               (review([99]), "EVIDENCE_SELECTION_INVALID"), (web, "WEB_DISABLED"),
                               (review([1], missing=[" "]), "INVALID_TOOL_ARGUMENTS")):
            with self.subTest(error=error):
                biz, llm, _, retrieval, _ = research_setup([attempt], grounded_answer("answered"))
                run = await self.query(biz)
                self.assertEqual((run.status, run.error_code), ("tool_failed", error))
                retrieval.retrieve_many.assert_awaited_once()
                llm.generate_answer.assert_not_awaited()

    async def test_unchanged_passages_are_not_new_evidence_and_partial_answer_keeps_its_source(self):
        missing = ["连接存储的超时时间"]
        biz, llm, _, retrieval, _ = research_setup(
            [followup("存储连接超时", based_on=[1]),
             followup("数据库超时配置", based_on=[1], call_id="last"), review([1], missing=missing)],
            grounded_answer("insufficient", claims=[
                {"text": "先加载配置。", "evidence_ids": ["E1"], "code_evidence_id": None},
            ], missing=missing),
        )
        run = await self.query(biz)
        self.assertEqual((run.status, run.exploration_stop_reason), ("insufficient", "no_new_evidence"))
        self.assertEqual(retrieval.retrieve_many.await_count, 3)
        self.assertEqual([t["function"]["name"] for t in llm.tools[-1]], ["finish_research"])
        self.assertEqual([e.data["citation_ids"] for e in run.events if e.kind == "materials_prepared"],
                         [[1], [], [], []])
        self.assertEqual(json.loads(run.final_request[-1]["content"])["selection"]["missing"], missing)
        self.assertIn("先加载配置", run.answer)
        self.assertIn(missing[0], run.answer)

    async def test_four_distinct_hops_reserve_last_review_and_generation(self):
        actions = [followup(f"预案 R{i} 的后续流程", based_on=[i], call_id=f"hop{i}") for i in range(1, 5)]
        biz, llm, _, retrieval, _ = research_setup(
            [*actions, review([5])],
            grounded_answer("answered", claims=[
                {"text": "切换时限为 45 秒。", "evidence_ids": ["E1"], "code_evidence_id": None},
            ]),
            contents=("使用预案 R1。", "R1 见 R2。", "R2 见 R3。", "R3 见 R4。", "R4 切换时限为 45 秒。"),
        )
        retrieval.retrieve_many.side_effect = [[hit] for hit in retrieval.retrieve_many.return_value]
        run = await biz.query("切换时限是多少？", [1], user_id=1)
        self.assertEqual((run.status, run.usage.model_calls, run.usage.tool_calls), ("completed", 6, 6))
        self.assertEqual(retrieval.retrieve_many.await_count, 5)
        self.assertEqual([t["function"]["name"] for t in llm.tools[-1]], ["finish_research"])
        self.assertEqual([s.citation_id for s in run.sources], [5])
        self.assertEqual(run.evidence_catalog[0].citation_id, 5)
        self.assertEqual(run.usage.final_reserved_tokens, 0)

    async def test_cannot_search_during_last_review(self):
        biz, llm, _, retrieval, _ = research_setup(
            [followup("存储连接超时")], grounded_answer("answered"), limits=RunLimits(model_calls=2),
        )
        run = await self.query(biz)
        self.assertEqual((run.status, run.error_code), ("tool_failed", "REVIEW_ONLY"))
        retrieval.retrieve_many.assert_awaited_once()
        llm.generate_answer.assert_not_awaited()

    async def test_local_answer_must_match_review_and_cite_selected_evidence(self):
        for decision, evidence, code in ((review([1], missing=["时限"]), "E1", "EVIDENCE_SELECTION_MISMATCH"),
                                         (review([1]), "E2", "INVALID_EVIDENCE_ID")):
            with self.subTest(code=code):
                biz, _, _, _, _ = research_setup(
                    [decision], grounded_answer("answered", claims=[
                        {"text": "先加载配置。", "evidence_ids": [evidence], "code_evidence_id": None},
                    ]), contents=("先加载配置。", "无关条目。"),
                )
                run = await self.query(biz)
                self.assertEqual((run.status, run.error_code, run.answer), ("invalid_answer", code, ""))

    async def test_revoked_access_blocks_followup(self):
        biz, llm, executor, retrieval, _ = research_setup([followup("详情", based_on=[1])], grounded_answer("answered"))
        executor._kb_repo.get_by_id.side_effect = [SimpleNamespace(owner_id=n) for n in (1, 1, 2)]
        run = await self.query(biz)
        self.assertEqual((run.status, run.error_code), ("tool_failed", "KNOWLEDGE_BASE_FORBIDDEN"))
        retrieval.retrieve_many.assert_awaited_once()
        llm.generate_answer.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
