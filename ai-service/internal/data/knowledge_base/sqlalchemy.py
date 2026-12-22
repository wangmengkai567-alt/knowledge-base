"""通过 SQLAlchemy 读写知识库，并聚合文档与分块数量。"""

from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from internal.biz.entity import KnowledgeBase
from internal.biz.repo import KnowledgeBaseRepo
from internal.data.converter import knowledge_base_do_to_po, knowledge_base_po_to_do
from internal.data.models import ChunkPO, DocumentPO, KnowledgeBasePO


class SQLAlchemyKnowledgeBaseRepo(KnowledgeBaseRepo):
    """KnowledgeBaseRepo 的 SQLAlchemy 异步实现。"""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """保存异步数据库会话工厂；每次仓储操作通过它创建独立会话。"""
        self._session_factory = session_factory

    async def create(self, kb: KnowledgeBase) -> KnowledgeBase:
        """插入一条知识库并返回数据库分配的 ID。"""
        async with self._session_factory() as session:
            po = knowledge_base_do_to_po(kb)
            session.add(po)
            await session.commit()
            await session.refresh(po)
            return knowledge_base_po_to_do(po)

    async def get_by_id(self, kb_id: int) -> KnowledgeBase | None:
        """按主键查询；不存在返回 None。"""
        async with self._session_factory() as session:
            stmt = select(KnowledgeBasePO).where(KnowledgeBasePO.id == kb_id)
            result = await session.execute(stmt)
            po = result.scalar_one_or_none()
            if po is None:
                return None
            kb = knowledge_base_po_to_do(po)
        await self._attach_counts([kb])
        return kb

    async def list_by_owner(self, owner_id: int) -> list[KnowledgeBase]:
        """列出指定所有者的知识库，按创建时间倒序。"""
        async with self._session_factory() as session:
            stmt = (
                select(KnowledgeBasePO)
                .where(KnowledgeBasePO.owner_id == owner_id)
                .order_by(KnowledgeBasePO.created_at.desc())
            )
            result = await session.execute(stmt)
            kbs = [knowledge_base_po_to_do(po) for po in result.scalars().all()]
        await self._attach_counts(kbs)
        return kbs

    async def update(self, kb: KnowledgeBase) -> KnowledgeBase:
        """更新名称 / 描述 / 图标 / 状态，再按 id 读回（带最新计数）。"""
        if kb.id is None:
            raise ValueError("knowledge base id is required for update")
        async with self._session_factory() as session:
            stmt = (
                update(KnowledgeBasePO)
                .where(KnowledgeBasePO.id == kb.id)
                .values(
                    name=kb.name,
                    description=kb.description,
                    icon=kb.icon,
                    status=int(kb.status),
                )
            )
            await session.execute(stmt)
            await session.commit()
        updated = await self.get_by_id(kb.id)
        if updated is None:
            raise ValueError(f"knowledge base {kb.id} disappeared after update")
        return updated

    async def delete(self, kb_id: int) -> bool:
        """删除知识库行本身。文档 / 分块 / 向量由 Biz 先级联清掉。"""
        async with self._session_factory() as session:
            stmt = delete(KnowledgeBasePO).where(KnowledgeBasePO.id == kb_id)
            result = await session.execute(stmt)
            await session.commit()
            return result.rowcount > 0

    async def _attach_counts(self, kbs: list[KnowledgeBase]) -> None:
        """仅统计文档与知识库所有者一致的文档数和分块数。"""
        if not kbs:
            return
        kb_ids = [kb.id for kb in kbs if kb.id is not None]
        if not kb_ids:
            return
        async with self._session_factory() as session:
            doc_stmt = (
                select(DocumentPO.knowledge_base_id, func.count())
                .join(KnowledgeBasePO, KnowledgeBasePO.id == DocumentPO.knowledge_base_id)
                .where(DocumentPO.knowledge_base_id.in_(kb_ids), DocumentPO.user_id == KnowledgeBasePO.owner_id)
                .group_by(DocumentPO.knowledge_base_id)
            )
            doc_result = await session.execute(doc_stmt)
            doc_counts = {kb_id: count for kb_id, count in doc_result.all()}

            chunk_stmt = doc_stmt.join_from(DocumentPO, ChunkPO, ChunkPO.document_id == DocumentPO.id)
            chunk_result = await session.execute(chunk_stmt)
            chunk_counts = {kb_id: count for kb_id, count in chunk_result.all()}

        for kb in kbs:
            if kb.id is None:
                continue
            kb.doc_count = int(doc_counts.get(kb.id, 0))
            kb.chunk_count = int(chunk_counts.get(kb.id, 0))
