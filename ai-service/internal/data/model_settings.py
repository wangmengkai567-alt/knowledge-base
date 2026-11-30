"""持久化账号模型设置、保护凭据，并在切换嵌入模型前重建该账号的向量。"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4
from weakref import WeakValueDictionary

from cryptography.fernet import Fernet
from sqlalchemy import select, text, update

from api.openapi.schemas.model_settings import ModelSettingsView, ModelSettingsWrite
from internal.biz.constants import EmbeddingStatus
from internal.biz.ingestion_state import stage_state
from internal.data.models import ChunkPO, DocumentPO, KnowledgeBasePO, UserModelSettingsPO, UserPO
from pkg.errors.base import APIError
from pkg.errors.codes import ErrorCode

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


def initialize_cipher(directory: str) -> Fernet:
    """把密钥保存在上传卷内，确保进程重启和并发启动使用同一个密钥。"""
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    key_path = folder / ".model-settings.key"
    if not key_path.exists():
        fd, temporary = tempfile.mkstemp(dir=folder)
        try:
            with os.fdopen(fd, "wb") as key_file:
                key_file.write(Fernet.generate_key())
                key_file.flush()
                os.fsync(key_file.fileno())
            with suppress(FileExistsError):
                os.link(temporary, key_path)
        finally:
            os.unlink(temporary)
    return Fernet(key_path.read_bytes())


@dataclass(frozen=True)
class AccountModels:
    settings: ModelSettingsWrite
    generation: str

    def view(self) -> ModelSettingsView:
        return ModelSettingsView(**self.settings.model_dump())


class AccountModelStore:
    def __init__(self, sessions: async_sessionmaker, upload_dir: str) -> None:
        self._sessions = sessions
        self._upload_dir = upload_dir
        self._cipher: Fernet | None = None
        self._locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()

    async def initialize(self) -> None:
        key_path = Path(self._upload_dir) / ".model-settings.key"
        if not key_path.exists():
            async with self._sessions() as session:
                saved_user = await session.scalar(select(UserModelSettingsPO.user_id).limit(1))
                if saved_user is not None and not key_path.exists():
                    raise RuntimeError("模型配置加密密钥缺失，请恢复原上传卷")
        self._cipher = await asyncio.to_thread(initialize_cipher, self._upload_dir)

    @asynccontextmanager
    async def mutation(self, user_id: int):
        """串行化同账号的索引修改和设置提交，避免用旧模型写入新索引。"""
        lock = self._locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[user_id] = lock
        async with lock, self._sessions() as session, session.begin():
            if session.get_bind().dialect.name == "postgresql":
                # 用户 ID 为 BIGINT。事务结束或连接断开时 PostgreSQL 会释放互斥锁。
                await session.execute(text("SELECT pg_advisory_xact_lock(:account)"), {"account": user_id})
            yield session

    def _encode(self, settings: ModelSettingsWrite) -> bytes:
        payload = settings.model_dump(mode="json")
        for name in ("chat", "embedding", "rerank"):
            endpoint = getattr(settings, name)
            if endpoint is not None:
                payload[name]["api_key"] = endpoint.credential()
        assert self._cipher is not None
        return self._cipher.encrypt(json.dumps(payload, ensure_ascii=False).encode())

    async def load(self, user_id: int) -> AccountModels | None:
        async with self._sessions() as session:
            row = await session.get(UserModelSettingsPO, user_id)
            if row is None:
                return None
            assert self._cipher is not None
            return AccountModels(
                ModelSettingsWrite.model_validate_json(self._cipher.decrypt(row.settings)),
                row.vector_generation,
            )

    async def require(self, user_id: int) -> AccountModels:
        account = await self.load(user_id)
        if account is None:
            raise APIError(code=ErrorCode.INVALID_REQUEST, reason="MODELS_NOT_CONFIGURED",
                           message="请先在「模型设置」中配置聊天和 Embedding 模型")
        return account

    async def review(self, user_id: int) -> ModelSettingsView:
        configured = await self.load(user_id)
        return configured.view() if configured else ModelSettingsView()

    async def embedding_name(self, user_id: int) -> str:
        configured = await self.load(user_id)
        return configured.settings.embedding.model if configured else ""

    @staticmethod
    def _keep_credentials(candidate: ModelSettingsWrite, saved: ModelSettingsWrite | None) -> None:
        for name, label in (("chat", "聊天"), ("embedding", "Embedding"), ("rerank", "Rerank")):
            endpoint = getattr(candidate, name)
            if endpoint is None:
                continue
            if endpoint.api_key is not None and endpoint.api_key.get_secret_value().strip():
                continue
            old = getattr(saved, name) if saved else None
            if old is None or (old.provider, old.base_url) != (endpoint.provider, endpoint.base_url):
                raise APIError(code=ErrorCode.INVALID_REQUEST, reason="MODEL_KEY_REQUIRED",
                               message=f"请填写 {label} 接口的 API Key")
            endpoint.api_key = old.api_key

    async def save(
        self,
        user_id: int,
        candidate: ModelSettingsWrite,
        build_vectors: Callable[[AccountModels, list[int], AsyncSession], Awaitable[None]],
    ) -> ModelSettingsView:
        async with self.mutation(user_id) as session:
            saved = await self.load(user_id)
            self._keep_credentials(candidate, saved.settings if saved else None)
            embedding_fields = candidate.embedding.model_dump()
            rebuild = saved is None or embedding_fields != saved.settings.embedding.model_dump()
            generation = str(uuid4()) if rebuild else saved.generation
            pending = AccountModels(candidate, generation)

            if rebuild:
                docs = (await session.scalars(
                    select(DocumentPO).where(DocumentPO.user_id == user_id).order_by(DocumentPO.id)
                )).all()
                eligible = [doc for doc in docs if all(
                    doc.stages.get(stage, {}).get("status") == "completed"
                    for stage in ("parse", "chunk")
                )]
                await build_vectors(pending, [doc.id for doc in eligible], session)
                for doc in eligible:
                    await session.execute(update(ChunkPO).where(ChunkPO.document_id == doc.id).values(
                        embedding_status=int(EmbeddingStatus.COMPLETED)
                    ))
                    doc.stages = {**doc.stages, "vector": stage_state("completed")}

            values = self._encode(candidate)
            row = await session.get(UserModelSettingsPO, user_id)
            if row is None:
                session.add(UserModelSettingsPO(user_id=user_id, settings=values,
                                                vector_generation=generation))
            else:
                row.settings = values
                row.vector_generation = generation
            await session.execute(update(KnowledgeBasePO).where(
                KnowledgeBasePO.owner_id == user_id
            ).values(embedding_model=candidate.embedding.model))
            return pending.view()

    async def import_legacy(self, email: str, configured: Callable[[], ModelSettingsWrite]) -> bool:
        """仅通过管理员的迁移命令导入已有账号，保留其现有向量和页面设置。"""
        async with self._sessions() as session:
            user_id = await session.scalar(select(UserPO.id).where(UserPO.email == email))
        if user_id is None:
            raise ValueError("找不到指定邮箱的已有账号")
        async with self.mutation(user_id) as session:
            if await session.get(UserModelSettingsPO, user_id) is not None:
                return False
            candidate = configured()
            self._keep_credentials(candidate, None)
            session.add(UserModelSettingsPO(user_id=user_id, settings=self._encode(candidate),
                                            vector_generation=""))
            return True
