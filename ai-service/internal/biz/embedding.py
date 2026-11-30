"""向量与关键词独立维护；向量按批记录成功，重试不重算已完成分块。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from typing import TYPE_CHECKING

from internal.biz.constants import EmbeddingStatus
from internal.biz.table_meta import index_metadata

if TYPE_CHECKING:
    from internal.biz.entity import Chunk
    from internal.biz.repo import (
        ChunkRepo,
        DocumentRepo,
        EmbeddingProvider,
        KeywordStore,
        VectorStore,
    )


# 为文档分块建立、核实和删除向量及关键词索引，并记录向量处理进度。
class EmbeddingBiz:
    def __init__(
        self,
        chunk_repo: ChunkRepo,
        embedding_provider: EmbeddingProvider | None,
        vector_store: VectorStore,
        document_repo: DocumentRepo,
        batch_size: int = 32,
        keyword_store: KeywordStore | None = None,
        account_embedding: Callable[[int], Awaitable[tuple[EmbeddingProvider, VectorStore] | None]] | None = None,
    ) -> None:
        """注入索引依赖；batch_size 为每批嵌入的分块数，keyword_store 为关键词索引。"""
        self._chunk_repo = chunk_repo
        self._embedding_provider = embedding_provider
        self._vector_store = vector_store
        self._document_repo = document_repo
        self._batch_size = batch_size
        self._keyword_store = keyword_store
        self._account_embedding = account_embedding

    @property
    def keyword_required(self) -> bool:
        """当前是否需要关键词索引；入库编排用它决定执行还是跳过 keyword 步骤。"""
        return self._keyword_store is not None

    async def _index_inputs(self, document_id: int, chunks: list[Chunk]) -> tuple[list, list, list]:
        """把已持久化分块转换为索引所需的 ID、文本和元数据三个等长列表。

        索引文本包含文件名与正文；元数据包含文档和知识库 ID，供召回时隔离知识库。
        文档不存在、分块无 ID 或正文为空时抛出异常，避免写入无法追溯的索引。
        """
        doc = await self._document_repo.get_by_id(document_id)
        if doc is None:
            raise ValueError("索引所属文档不存在")
        if not chunks or any(c.id is None or not c.content.strip() for c in chunks):
            raise ValueError("索引需要非空且已持久化的分块")
        return (
            [c.id for c in chunks],
            [f"{doc.filename}\n{c.content}" for c in chunks],
            [
                {
                    "document_id": document_id,
                    "knowledge_base_id": doc.knowledge_base_id,
                    "position": c.position,
                    **index_metadata(c.content),
                }
                for c in chunks
            ],
        )

    async def reconcile_vectors(self, document_id: int, chunks: list[Chunk]) -> bool:
        """核对真实向量及归属，不根据旧的 COMPLETED 标记推断存在。"""
        doc = await self._document_repo.get_by_id(document_id)
        if doc is None or not chunks:
            return False
        ids = [c.id for c in chunks]
        index = self._vector_store
        if self._account_embedding is not None:
            configured = await self._account_embedding(doc.user_id)
            if configured is None:
                return False
            _, index = configured
        existing = await index.existing_ids(ids, document_id, doc.knowledge_base_id)
        for status, selected in (
            (EmbeddingStatus.COMPLETED, [c.id for c in chunks if c.id in existing]),
            (EmbeddingStatus.FAILED, [c.id for c in chunks if c.id not in existing]),
        ):
            if selected:
                await self._chunk_repo.update_embedding_status(selected, status)
        return len(existing) == len(chunks)

    async def embed_document(self, document_id: int, chunks: list[Chunk]) -> int:
        """批量生成未完成分块的向量并写入索引，返回本次成功处理的分块数。

        chunks 应是核对真实向量后重新读取的分块，已完成分块会被跳过。
        各批独立记录完成或失败；发生批次错误时仍处理后续批次，最后汇总抛出错误。
        本函数只维护向量索引，关键词索引由独立步骤建立。
        """
        # 调用方先核对真实向量并同步状态，这里只计算仍未完成的分块。
        provider = self._embedding_provider
        index = self._vector_store
        if self._account_embedding is not None:
            doc = await self._document_repo.get_by_id(document_id)
            configured = await self._account_embedding(doc.user_id) if doc is not None else None
            if configured is None:
                raise ValueError("请先在「模型设置」中配置 Embedding 模型")
            provider, index = configured
        if provider is None:
            raise ValueError("Embedding 模型未配置")
        pending = [c for c in chunks if c.embedding_status != EmbeddingStatus.COMPLETED]
        processed = 0
        errors = []
        for start in range(0, len(pending), self._batch_size):
            batch = pending[start : start + self._batch_size]
            ids = [c.id for c in batch]
            try:
                ids, texts, metadata = await self._index_inputs(document_id, batch)
                result = await provider.embed(texts)
                if len(result.vectors) != len(ids):
                    raise ValueError("嵌入结果数量与分块不符")
                # 先写向量再标记成功；各批独立记录，后续批失败不抹掉已完成进度。
                await index.upsert(ids, result.vectors, metadata)
                await self._chunk_repo.update_embedding_status(ids, EmbeddingStatus.COMPLETED)
                processed += len(batch)
            except Exception as exc:
                await self._chunk_repo.update_embedding_status(ids, EmbeddingStatus.FAILED)
                errors.append(str(exc))
        if errors:
            raise RuntimeError("；".join(errors)[:1000])
        return processed

    async def rebuild_vectors(
        self, document_id: int, provider: EmbeddingProvider, index: VectorStore,
    ) -> None:
        """从同一份分块生成新模型向量，保持当前入库状态直到配置切换。"""
        chunks = await self._chunk_repo.list_by_document(document_id)
        ids, texts, metadata = await self._index_inputs(document_id, chunks)
        for start in range(0, len(ids), self._batch_size):
            end = start + self._batch_size
            batch = await provider.embed(texts[start:end])
            if len(batch.vectors) != len(ids[start:end]):
                raise ValueError("嵌入结果数量与分块不符")
            await index.upsert(ids[start:end], batch.vectors, metadata[start:end])

    async def index_keywords(self, document_id: int, chunks: list[Chunk]) -> None:
        """为文档全部当前分块建立关键词索引，并核对实际索引的 ID 与归属。

        不调用嵌入模型；索引未覆盖全部分块时抛出异常，由入库编排记录失败。
        """
        if self._keyword_store is None:
            raise ValueError("当前检索配置不需要关键词索引")
        ids, texts, metadata = await self._index_inputs(document_id, chunks)
        await self._keyword_store.index(ids, texts, metadata)
        doc = await self._document_repo.get_by_id(document_id)
        existing = await self._keyword_store.existing_ids(ids, document_id, doc.knowledge_base_id)
        if set(ids) != existing:
            raise ValueError("关键词索引未覆盖当前全部分块")

    async def delete_embeddings(self, document_id: int, chunks: list[Chunk]) -> int:
        """删除传入分块对应的向量及已启用的关键词索引，返回这些分块 ID 的数量。

        本函数不删除数据库中的分块正文；由调用方在索引清理成功后继续删除或替换分块。
        """
        ids = [c.id for c in chunks if c.id is not None]
        index = self._vector_store
        if self._account_embedding is not None:
            doc = await self._document_repo.get_by_id(document_id)
            configured = await self._account_embedding(doc.user_id) if doc is not None else None
            if configured is not None:
                _, index = configured
        await index.delete(ids)
        if self._keyword_store is not None:
            await self._keyword_store.delete(ids)
        return len(ids)
