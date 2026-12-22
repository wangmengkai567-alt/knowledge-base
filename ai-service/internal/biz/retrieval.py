"""
internal/biz/retrieval.py — 知识库检索业务逻辑

RetrievalBiz 负责：
- 规划查询、召回候选、补齐来源，并按配置重排和筛选结果。

"""

from __future__ import annotations

import asyncio
from itertools import islice, zip_longest
from typing import TYPE_CHECKING, TypeVar

import structlog

from internal.biz.entity import RetrievalResult, RetrievedChunk, SourceScore
from internal.biz.materials import select_materials
from internal.biz.query_plan import QueryPlan, plan_query
from internal.biz.rrf import reciprocal_rank_fusion
from internal.biz.run_timing import measure_latency
from pkg.errors.base import RAGError

logger = structlog.get_logger()

# 每个查询变体向检索器请求的候选分块数，按 top_k 的 4 倍计算，再限制在以下范围内。
# 这是进入后续重排和筛选的候选数量；最终结果仍按请求的 top_k 截取。
_RERANK_CANDIDATE_CAP = 64    # 请求候选数量的上限，限制每个查询变体的检索规模。
_RERANK_CANDIDATE_FLOOR = 32  # 请求候选数量的下限，避免 top_k 较小时只检索少量分块。
# 下限仅约束请求数量；符合条件的分块不足时，检索器实际返回的数量可以少于 32。
# 问答最多选 50 个知识库，每库前两名均可进入单次重排，剩余位置按同样顺序分配。
_CROSS_BASE_RERANK_LIMIT = 100

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from internal.biz.entity import EmbeddingResult
    from internal.biz.repo import ChunkRepo, DocumentRepo, EmbeddingProvider, Reranker, Retriever


_Result = TypeVar("_Result")


async def _gather_retrieval(tasks: list[asyncio.Task[_Result]]) -> list[_Result]:
    """任一召回失败或被取消时，等其余分支完成取消清理再结束检索。"""
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        for task in tasks:
            if not task.done() and not task.cancelling():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


def _allocate_candidates(hits: list[RetrievalResult], top_k: int, part_count: int) -> list[RetrievalResult]:
    """按分项 Top-1、库、分项 Top-2、文档和剩余候选依次分配。"""
    hits.sort(key=lambda hit: (hit.score is not None, hit.score), reverse=True)
    by_part: list[list[tuple[float, RetrievalResult]]] = [[] for _ in range(part_count)]
    for hit in hits:
        for part, similarity in hit.focused_scores.items():
            by_part[part - 1].append((similarity, hit))
    top_by_part = [
        [hit for _, hit in sorted(candidates, key=lambda pair: pair[0], reverse=True)[:2]]
        for candidates in by_part
    ]

    selected: dict[int, RetrievalResult] = {}

    def fill(candidates: Iterable[RetrievalResult]) -> None:
        for hit in candidates:
            if len(selected) >= top_k:
                break
            selected.setdefault(hit.chunk_id, hit)

    def one_per(key: Callable[[RetrievalResult], int]) -> Iterator[RetrievalResult]:
        seen = {key(hit) for hit in selected.values()}
        for hit in hits:
            value = key(hit)
            if value not in seen:
                seen.add(value)
                yield hit

    fill(part[0] for part in top_by_part if part)
    fill(one_per(lambda hit: hit.knowledge_base_id))
    fill(part[1] for part in top_by_part if len(part) > 1)
    fill(one_per(lambda hit: hit.document_id))
    fill(hits)

    missed_parts = [
        {"part": index, "reason": "top_k_truncated" if part else "not_recalled"}
        for index, part in enumerate(top_by_part, 1)
        if not any(hit.chunk_id in selected for hit in part)
    ]
    if missed_parts:
        logger.info("part_coverage_incomplete", missed_parts=missed_parts)
    return list(selected.values())


class RetrievalBiz:
    """统一检索业务：规划查询、召回候选、补全来源，再按配置重排与筛选。

    搜索列表可按文档去重，问答保留多个相关分块；底层检索策略由注入的 Retriever 决定。
    """

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        retriever: Retriever,
        chunk_repo: ChunkRepo,
        document_repo: DocumentRepo,
        reranker: Reranker | None = None,
        rerank_enabled: bool = False,
        min_relevance: float = 0.0,
        query_expand_enabled: bool = False,
        max_query_variants: int = 3,
        rrf_k: int = 60,
    ) -> None:
        """配置召回、重排和查询扩展；min_relevance 为重排分阈值，rrf_k 为排名融合参数。"""
        self._embedding_provider = embedding_provider
        self._retriever = retriever
        self._chunk_repo = chunk_repo
        self._document_repo = document_repo
        # Reranker 重排序：仅当开启且实例存在时启用。
        self._reranker = reranker
        if rerank_enabled and reranker is None:
            raise ValueError("rerank_enabled requires a reranker")
        self._rerank_enabled = rerank_enabled
        # 开启重排后，结合分数门槛和问题中的术语筛选资料，避免保留无关候选。
        self._min_relevance = min_relevance if self._rerank_enabled else 0.0
        self._query_expand_enabled = query_expand_enabled
        self._max_query_variants = max_query_variants
        self._rrf_k = rrf_k

    async def retrieve_many(
        self, query: str, knowledge_base_ids: list[int] | tuple[int, ...], top_k: int, *,
        rerank: bool | None = None, prioritize_parts: bool = False,
    ) -> list[RetrievalResult]:
        """问答和只读工具共用跨库协调；任何分支失败都停止其余分支。"""
        if rerank is True and not self._rerank_enabled:
            raise RAGError(reason="RERANK_UNAVAILABLE", message="当前问答服务未启用重排")
        use_rerank = self._rerank_enabled if rerank is None else rerank
        plan = plan_query(
            query, expand=self._query_expand_enabled, max_variants=self._max_query_variants,
            prioritize_parts=prioritize_parts and not use_rerank,
        )
        hits = await self._retrieve_from_bases(
            plan, knowledge_base_ids, top_k,
            rerank=use_rerank,
            apply_threshold=True, dedupe_by_document=False,
        )
        # 只有同类型、同计算方式的分数可跨库比较，不能直接混排余弦分与 RRF 分。
        if len({(hit.score_type, hit.score_method) for hit in hits}) > 1:
            raise RAGError(reason="INCOMPARABLE_SCORES", message="不同类型的检索分不能混合排序")
        return _allocate_candidates(hits, top_k, len(plan.focused_variants))

    async def retrieve(
        self,
        query: str,
        knowledge_base_id: int,
        top_k: int = 10,
        apply_threshold: bool = True,
        dedupe_by_document: bool = True,
    ) -> list[RetrievalResult]:
        """检索与 query 最相关的 chunks。

        流程：
        1. 规划 query：自然语言拆成语义变体 + BM25 主题词
        2. 批量嵌入变体并并行召回，RRF 融合
        3. 批量获取 chunk / document 详情
        4. 组装 RetrievalResult 列表
        5. 可选：按 document_id 去重（搜索列表每篇文档只展示一次；
            RAG 必须关闭，否则长文档其余相关块进不了 LLM）
        6. 可选重排序（Reranker，整条链路只在这里排一次）
        """
        plan = plan_query(query, expand=self._query_expand_enabled, max_variants=self._max_query_variants)
        return await self._retrieve_from_bases(
            plan, (knowledge_base_id,), top_k, rerank=self._rerank_enabled,
            apply_threshold=apply_threshold, dedupe_by_document=dedupe_by_document,
        )

    async def _retrieve_from_bases(
        self,
        plan: QueryPlan,
        knowledge_base_ids: list[int] | tuple[int, ...],
        top_k: int,
        *,
        rerank: bool,
        apply_threshold: bool,
        dedupe_by_document: bool,
    ) -> list[RetrievalResult]:
        if not knowledge_base_ids or top_k <= 0:
            return []
        if not plan.original:
            logger.warning("empty_query_skip_retrieval")
            return []

        embedding_task: asyncio.Task[EmbeddingResult] | None = None

        async def retrieve_base(knowledge_base_id: int) -> list[RetrievalResult]:
            nonlocal embedding_task
            # 各路召回在 top-k 前限定就绪文档，避免保留的旧索引耗尽候选。
            with measure_latency("database"):
                document_ids = await self._document_repo.list_ready_ids(knowledge_base_id)
            if not document_ids:
                return []

            # 首个有就绪文档的分支发起嵌入，其余分支等待同一任务。
            if embedding_task is None:
                embedding_task = asyncio.create_task(self._embed_query(plan))
            vectors = (await embedding_task).vectors
            return await self._collect_candidates(
                plan, vectors, knowledge_base_id, document_ids, top_k,
                dedupe_by_document=dedupe_by_document,
            )

        tasks = [asyncio.create_task(retrieve_base(kid)) for kid in dict.fromkeys(knowledge_base_ids)]
        batches = await _gather_retrieval(tasks)
        batches = [batch for batch in batches if batch]
        if not rerank or not batches:
            # 库内截断只限制普通候选，分项候选留给全局 Top-k 分配。
            return [hit for batch in batches for rank, hit in enumerate(batch)
                    if rank < top_k or hit.focused_scores]

        if len(tasks) == 1:
            candidates = batches[0]
        else:
            # 先为每个库选入一条，再逐轮选入下一名；已耗尽的库让出剩余位置。
            ranked_rounds = zip_longest(*batches)
            candidates = list(islice(
                (hit for row in ranked_rounds for hit in row if hit is not None),
                _CROSS_BASE_RERANK_LIMIT,
            ))

        assert self._reranker is not None  # 初始化与调用入口已校验重排可用性。
        with measure_latency("rerank"):
            ranked = await self._reranker.rerank(plan.rerank_query or plan.original, candidates)
        if apply_threshold and self._min_relevance > 0:
            ranked = select_materials(plan.original, ranked, self._min_relevance)

        # 按各库原有顺序展开，供跨库结果层按分数和来源多样性分配 top_k。
        by_base: dict[int, list[RetrievalResult]] = {batch[0].knowledge_base_id: [] for batch in batches}
        for hit in ranked:
            by_base[hit.knowledge_base_id].append(hit)
        return [hit for batch in by_base.values() for hit in batch[:top_k]]

    async def _collect_candidates(
        self,
        plan: QueryPlan,
        vectors: list[list[float]],
        knowledge_base_id: int,
        document_ids: list[int],
        top_k: int,
        *,
        dedupe_by_document: bool,
    ) -> list[RetrievalResult]:
        # 根据查询计划执行检索，返回分块 ID 和各路检索分数。
        with measure_latency("recall"):
            raw_results = await self._multi_retrieve(
                plan=plan,
                vectors=vectors,
                top_k=top_k,
                filter_metadata={"knowledge_base_id": knowledge_base_id},
                document_ids=document_ids,
            )

        if not raw_results:
            logger.info("no_retrieval_results", knowledge_base_id=knowledge_base_id)
            return []

        # 3. 批量获取 chunk 详情
        chunk_ids = [item.chunk_id for item in raw_results]
        with measure_latency("database"):
            chunks = await self._chunk_repo.get_by_ids(chunk_ids)
        # 按分块 ID 建立索引，供后面组装正文和来源信息。
        chunk_map = {c.id: c for c in chunks}

        # 4. 批量读取命中文档的检索元数据
        doc_ids = list({c.document_id for c in chunks})
        with measure_latency("database"):
            documents = await self._document_repo.get_ready_search_metadata(doc_ids)
        doc_map = {d.id: d for d in documents}

        # 5. 组装候选结果（不过早截断，保留全部候选供 Reranker 重排序）
        candidates: list[RetrievalResult] = []
        for raw in raw_results:
            chunk_id, score = raw.chunk_id, raw.score
            chunk = chunk_map.get(chunk_id)
            if chunk is None:
                continue

            doc = doc_map.get(chunk.document_id)
            if doc is None:
                continue

            # 根据数据库中的文档归属再次核对知识库 ID，不仅依赖索引 metadata。
            if doc.knowledge_base_id != knowledge_base_id:
                continue

            candidates.append(RetrievalResult(
                chunk_id=chunk_id,
                score=score,
                score_type=raw.score_type,
                score_method=raw.score_method,
                scores=raw.scores,
                focused_scores=raw.focused_scores,
                chunk_content=chunk.content,
                chunk_position=chunk.position,
                document_id=doc.id,
                document_filename=doc.filename,
                knowledge_base_id=doc.knowledge_base_id,
                document_updated_at=doc.updated_at,
            ))

        # 搜索列表每篇文档保留最高分分块；问答调用关闭此选项，保留同文档的多个相关分块。
        if dedupe_by_document:
            doc_best: dict[int, RetrievalResult] = {}
            for r in candidates:
                prev = doc_best.get(r.document_id)
                if prev is None or r.score > prev.score:
                    doc_best[r.document_id] = r
            candidates = sorted(doc_best.values(), key=lambda x: x.score, reverse=True)

        return candidates

    async def _embed_query(self, plan: QueryPlan) -> EmbeddingResult:
        with measure_latency("embedding"):
            return await self._embedding_provider.embed(plan.embed_texts)

    async def _multi_retrieve(
        self,
        plan: QueryPlan,
        vectors: list[list[float]],
        top_k: int,
        filter_metadata: dict,
        document_ids: list[int],
    ) -> list[RetrievedChunk]:
        """用查询变体的向量并行检索，再用 RRF 融合。"""
        if len(vectors) != len(plan.embed_texts):
            raise ValueError("embedding response count does not match query variants")

        # 例如 top_k=5 或 8 时请求 32 个候选，top_k=10 时请求 40 个候选。
        # 该数量分别应用于每个查询变体；多个变体融合后的候选总数可以超过 64。
        branch_k = min(_RERANK_CANDIDATE_CAP, max(top_k * 4, _RERANK_CANDIDATE_FLOOR))
        tasks = [
            asyncio.create_task(self._retriever.retrieve(
                query_vector=vector,
                top_k=branch_k,
                filter_metadata=filter_metadata,
                document_ids=document_ids,
                query_text=text,
                keyword_query=plan_query(text, expand=False).lexical if text in plan.focused_variants else plan.lexical,
            ))
            for text, vector in zip(plan.embed_texts, vectors, strict=True)
        ]
        ranked_lists = await _gather_retrieval(tasks)

        if len(ranked_lists) == 1:
            return ranked_lists[0]

        # 多个查询变体按名次融合；原始各路分数保留在 scores 中供追溯。
        fused = reciprocal_rank_fusion(
            [[(item.chunk_id, item.score) for item in ranked] for ranked in ranked_lists],
            k=self._rrf_k,
        )
        logger.info(
            "parallel_query_fused",
            variant_count=len(ranked_lists),
            fused_count=len(fused),
        )
        method = f"query_variant_rrf(k={self._rrf_k}; rank starts at 1)"
        traces: dict[int, list[SourceScore]] = {}
        for index, ranked in enumerate(ranked_lists):
            for item in ranked:
                traces.setdefault(item.chunk_id, []).extend(
                    SourceScore(score.kind, score.value, f"query[{index}]:{score.method}")
                    for score in item.scores
                )
        focused_scores: dict[int, dict[int, float]] = {}
        if plan.focused_variants:
            # 多分项计划的第 0 路是原句，其余路按分项顺序登记向量分。
            for index, ranked in enumerate(ranked_lists[1:], 1):
                semantic = sorted(
                    ((score.value, item.chunk_id) for item in ranked for score in item.scores if score.kind == "vector"),
                    reverse=True,
                )
                for similarity, chunk_id in semantic[:2]:
                    focused_scores.setdefault(chunk_id, {})[index] = similarity
        return [RetrievedChunk(cid, score, "rrf", method,
                               [*traces[cid], SourceScore("rrf", score, method)], focused_scores.get(cid, {}))
                for cid, score in fused]
