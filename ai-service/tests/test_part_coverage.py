"""Deterministic regression tests for the program's first knowledge search."""

import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from internal.biz.entity import Chunk, DocumentSearchMetadata, EmbeddingResult, RetrievedChunk, SourceScore
from internal.biz.query_plan import plan_query
from internal.biz.retrieval import RetrievalBiz


class QueryPlanningTest(unittest.TestCase):
    def test_length_and_newlines_preserve_three_independent_questions(self):
        background = ("Telemetry 环境说明与任务背景。" * 30) + "预演会确认分工是否清楚。\n"
        query = background + "Nova N17 如何切换\nVega V42 如何重试\nOrion O91 保留多久？"
        self.assertGreater(len(query), 512)
        plan = plan_query(query, prioritize_parts=True)
        self.assertEqual(plan.focused_variants, (
            "nova n17 如何切换", "vega v42 如何重试", "orion o91 保留多久",
        ))
        self.assertEqual(plan.embed_texts, [" ".join(query.casefold().split()), *plan.focused_variants])

    def test_only_first_four_parts_receive_vectors(self):
        query = "；".join(f"Service V{index} 如何恢复" for index in range(1, 7))
        plan = plan_query(query, prioritize_parts=True)
        self.assertEqual(len(plan.embed_texts), 5)
        self.assertEqual(plan.focused_variants[-1], "service v4 如何恢复")

    def test_short_mixed_single_question_keeps_normal_variants(self):
        query = "请问 Atlas-07 和 Nova-42 的沙箱模式有什么区别？"
        plan = plan_query(query, prioritize_parts=True)
        self.assertEqual(plan, plan_query(query))
        self.assertEqual(plan.variants, (
            "请问 atlas-07 和 nova-42 的沙箱模式有什么区别？",
            "atlas-07 和 nova-42 的 sandbox 模式有什么区别",
            "atlas-07 和 nova-42 的沙箱模式有什么区别",
        ))


class PartAllocationTest(unittest.IsolatedAsyncioTestCase):
    async def retrieve(self, rankings, *, query="Nova N17 如何切换？Vega V42 如何重试？", top_k, bases, rerank=False):
        timestamp = datetime(2026, 1, 1, tzinfo=UTC)

        async def recall(*, filter_metadata, query_text, **kwargs):
            kb_id = filter_metadata["knowledge_base_id"]
            rows = rankings.get((kb_id, query_text), rankings.get((kb_id, "original"), []))
            return [RetrievedChunk(cid, 1 / rank, "rrf", "fixture", [SourceScore("vector", score, "cosine")])
                    for rank, (cid, score) in enumerate(rows, 1)]

        embedding = AsyncMock()
        embedding.embed.side_effect = lambda texts: EmbeddingResult([[1.0]] * len(texts), "fixture", 1)
        retriever = AsyncMock()
        retriever.retrieve.side_effect = recall
        chunk_repo = AsyncMock()
        chunk_repo.get_by_ids.side_effect = lambda ids: [Chunk(cid, cid, 0, f"Proof {cid}") for cid in ids]
        document_repo = AsyncMock()
        document_repo.list_ready_ids.side_effect = lambda kb_id: [kb_id]
        document_repo.get_ready_search_metadata.side_effect = lambda ids: [
            DocumentSearchMetadata(cid, cid // 100, f"proof-{cid}.md", timestamp) for cid in ids
        ]
        reranker = AsyncMock()
        reranker.rerank.side_effect = lambda _query, candidates: candidates
        retrieval = RetrievalBiz(
            embedding, retriever, chunk_repo, document_repo, reranker, rerank_enabled=True, query_expand_enabled=True,
        )
        hits = await retrieval.retrieve_many(query, bases, top_k, rerank=rerank, prioritize_parts=True)
        return [hit.chunk_id for hit in hits], embedding, reranker

    async def test_single_library_prioritizes_best_vector_match_for_each_part(self):
        ids, embedding, _ = await self.retrieve({
            (1, "original"): [(101, .9), (102, .8), (103, .1)],
            (1, "nova n17 如何切换"): [(101, .4), (102, .9)],
            (1, "vega v42 如何重试"): [(101, .1), (103, .9)],
        }, top_k=2, bases=[1])
        self.assertEqual(ids, [102, 103])
        self.assertEqual(embedding.embed.await_count, 1)
        self.assertEqual(len(embedding.embed.await_args.args[0]), 3)

    async def test_eight_libraries_reserve_part_top_one_before_library_slots(self):
        rankings = {(kb, "original"): [(kb * 100 + 1, .1)] for kb in range(2, 9)}
        rankings.update({
            (1, "original"): [(101, .6), (102, .5), (103, .4)],
            (1, "nova n17 如何切换"): [(101, .99), (103, .8)],
            (1, "vega v42 如何重试"): [(102, .98), (103, .7)],
        })
        ids, embedding, reranker = await self.retrieve(rankings, top_k=8, bases=list(range(1, 9)))
        self.assertEqual(ids, [101, 102, 201, 301, 401, 501, 601, 701])
        self.assertEqual(embedding.embed.await_count, 1)
        reranker.rerank.assert_not_awaited()
        ids, _, reranker = await self.retrieve(rankings, top_k=8, bases=list(range(1, 9)), rerank=True)
        self.assertEqual(ids, [101, 201, 301, 401, 501, 601, 701, 801])
        reranker.rerank.assert_awaited_once()

    async def test_part_top_two_follows_other_library_and_deduplicates(self):
        ids, _, _ = await self.retrieve({
            (1, "original"): [(101, .9), (105, .5), (102, .5), (103, .4)],
            (1, "nova n17 如何切换"): [(101, .99), (103, .8)],
            (1, "vega v42 如何重试"): [(102, .98), (103, .7)],
            (2, "original"): [(201, .1)],
        }, top_k=5, bases=[1, 2])
        self.assertEqual(ids, [101, 102, 201, 103, 105])

    async def test_small_top_k_distinguishes_truncation_from_no_recall(self):
        with patch("internal.biz.retrieval.logger.info") as log:
            ids, _, _ = await self.retrieve({
                (1, "original"): [(102, .8), (101, .7)],
                (1, "nova n17 如何切换"): [(101, .95)],
                (1, "vega v42 如何重试"): [(102, .99)],
                (1, "orion o91 保留多久"): [],
            }, query="Nova N17 如何切换？Vega V42 如何重试？Orion O91 保留多久？", top_k=1, bases=[1])
        self.assertEqual(ids, [101])
        log.assert_any_call("part_coverage_incomplete", missed_parts=[
            {"part": 2, "reason": "top_k_truncated"}, {"part": 3, "reason": "not_recalled"},
        ])
