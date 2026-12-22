"""组装数据库、Redis、检索、入库和问答依赖，创建 FastAPI 应用。

模块级 app 供 uvicorn 通过 cmd.wire:app 加载；_settings 提供启动参数。
建表、索引核实和资源关闭由 HTTPServer 的 lifespan 执行。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import redis.asyncio as aioredis
import structlog

from internal.biz.auth import AuthBiz
from internal.biz.chunk import ChunkBiz
from internal.biz.document import DocumentBiz
from internal.biz.embedding import EmbeddingBiz
from internal.biz.ingestion import IngestionBiz
from internal.biz.knowledge_base import KnowledgeBaseBiz
from internal.conf.config import AppConfig, get_settings
from internal.conf.logging import setup_logging
from internal.data.answer_runs import LocalAnswerRunStore
from internal.data.chunk.factory import create_chunk_repo
from internal.data.chunker.factory import create_text_chunker
from internal.data.database import create_engine, create_session_factory
from internal.data.document.factory import create_document_repo
from internal.data.keyword.factory import create_keyword_store
from internal.data.knowledge_base.factory import create_knowledge_base_repo
from internal.data.legacy_models import legacy_model_settings
from internal.data.model_settings import AccountModelStore
from internal.data.parser.factory import create_document_parser
from internal.data.storage.factory import create_file_storage_repo
from internal.data.user.factory import create_user_repo
from internal.data.vector_store.factory import create_vector_store
from internal.prompt.manager import PromptManager
from internal.server.http import HTTPServer
from internal.server.middleware.rate_limit import RateLimitSettings, create_rate_limiter
from internal.service.account_runtime import AccountRuntime
from internal.service.auth import AuthService
from internal.service.chunk import ChunkService
from internal.service.document import DocumentService
from internal.service.knowledge_base import KnowledgeBaseService
from internal.service.rag import RAGService
from pkg.session import SessionManager

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = structlog.get_logger()


def _create_redis_client(redis_url: str) -> aioredis.Redis:
    """创建供会话与限流共用的 Redis 客户端；开发环境安装 fakeredis 时使用内存模拟客户端。"""
    if os.environ.get("AI_ENV") == "dev":
        try:
            import fakeredis.aioredis
            return fakeredis.aioredis.FakeRedis(decode_responses=True)
        except ImportError:
            pass

    pool = aioredis.ConnectionPool.from_url(
        redis_url,
        decode_responses=True,
        max_connections=50,
        socket_timeout=5,
        socket_connect_timeout=5,
        retry_on_timeout=True,
    )
    return aioredis.Redis(connection_pool=pool)


def create_app() -> FastAPI:
    """初始化存储、模型与业务依赖，注册 HTTP 服务，返回 FastAPI 应用。"""
    settings = get_settings()
    setup_logging(settings.log)

    # ── DB ──
    engine = create_engine(settings.database)
    session_factory = create_session_factory(engine)

    # ── Redis ──
    redis_client = _create_redis_client(settings.redis.url)
    session_manager = SessionManager(
        redis_client=redis_client,
        redis_config=settings.redis,
        session_config=settings.session,
    )

    # ── Repo → Biz → Service ──
    user_repo = create_user_repo(session_factory)
    auth_biz = AuthBiz(
        user_repo=user_repo,
        session_manager=session_manager,
        session_config=settings.session,
        security_config=settings.security,
    )
    auth_service = AuthService(auth_biz=auth_biz)

    # ── Document 链路 ──
    document_repo = create_document_repo(session_factory)
    file_storage_repo = create_file_storage_repo(
        upload_dir=settings.storage.upload_dir,
    )

    # ── Chunk 链路 ──
    chunk_repo = create_chunk_repo(session_factory)
    text_chunker = create_text_chunker(
        chunk_size=settings.rag.chunk_size,
        chunk_overlap=settings.rag.chunk_overlap,
    )

    # ── 问答模型与提示模板 ──
    prompt_manager = PromptManager(template_dir=settings.prompt.template_dir)
    prompt_manager.load_all()

    vector_store = create_vector_store(
        provider=settings.vector_store.provider,
        session_factory=session_factory,
    )

    # 仅当启用 hybrid 检索时创建，避免纯向量场景的内存开销。
    keyword_store = None
    if settings.rag.retriever_provider == "hybrid":
        keyword_store = create_keyword_store(
            k1=settings.keyword_store.bm25_k1,
            b=settings.keyword_store.bm25_b,
        )
        logger.info(
            "keyword_store_initialized",
            k1=settings.keyword_store.bm25_k1,
            b=settings.keyword_store.bm25_b,
        )

    run_store = LocalAnswerRunStore(Path(__file__).resolve().parents[1] / "data" / "answer-runs")
    accounts = AccountModelStore(session_factory, settings.storage.upload_dir)
    kb_repo = create_knowledge_base_repo(session_factory)
    runtime = AccountRuntime(
        settings, accounts, session_factory, keyword_store, chunk_repo, document_repo, kb_repo,
        text_chunker, prompt_manager, run_store,
    )
    rag_service = RAGService(
        None, run_store, rerank_available=settings.rag.rerank_enabled,
        rerank_default=settings.rag.rerank_default,
    )

    async def initialize_models() -> None:
        await accounts.initialize()
        runtime.prepare_default_tokenizer()
        email = settings.model_settings_import_email.strip().lower()
        if email and await accounts.import_legacy(email, lambda: legacy_model_settings(settings)):
            logger.info("legacy_model_settings_imported")

    async def build_vectors(account, document_ids, session):
        await runtime.rebuild(account, document_ids, embedding_biz, session)

    embedding_biz = EmbeddingBiz(
        chunk_repo=chunk_repo,
        embedding_provider=None,
        account_embedding=runtime.embedding_for,
        vector_store=vector_store,
        batch_size=settings.embedding.batch_size,
        keyword_store=keyword_store,
        # 注入 document_repo，供索引 metadata 写入 knowledge_base_id，
        # 保障多知识库场景下 Retriever 能在存储层完成 kb 隔离。
        document_repo=document_repo,
    )

    # 删除分块前先清理对应向量与关键词；索引创建由 IngestionBiz 分步触发。
    chunk_biz = ChunkBiz(
        chunk_repo=chunk_repo,
        chunker=text_chunker,
        on_chunk_delete=embedding_biz.delete_embeddings,
    )
    # 入库状态、互斥和重试由同一编排器管理；文档删除也复用它的同文档锁。
    ingestion = IngestionBiz(document_repo, chunk_repo, chunk_biz, embedding_biz, create_document_parser)
    # 分块接口通过 DocumentBiz 确认文档存在。
    document_biz = DocumentBiz(
        document_repo=document_repo,
        file_storage_repo=file_storage_repo,
        ingestion=ingestion,
        kb_repo=kb_repo,
        max_file_size=settings.security.max_request_body_size,
        on_document_delete=chunk_biz.delete_chunks,
        account_mutation=accounts.mutation,
    )
    chunk_service = ChunkService(chunk_biz=chunk_biz, document_biz=document_biz)
    document_service = DocumentService(
        document_biz=document_biz,
    )

    kb_biz = KnowledgeBaseBiz(
        kb_repo=kb_repo,
        document_repo=document_repo,
        document_biz=document_biz,
        account_embedding_name=accounts.embedding_name,
        default_chunk_size=settings.rag.chunk_size,
        default_chunk_overlap=settings.rag.chunk_overlap,
    )
    knowledge_base_service = KnowledgeBaseService(kb_biz=kb_biz)

    # ── 请求限流器：限制一个统计窗口内的请求次数 ──
    # 开发环境使用进程内计数，其他环境使用 Redis；真正的拦截由 HTTP 限流中间件执行。
    use_redis_limiter = os.environ.get("AI_ENV") != "dev"
    rate_limiter = create_rate_limiter(
        use_redis=use_redis_limiter,
        redis_client=redis_client if use_redis_limiter else None,
    )
    # standard_limit/heavy_limit 分别是普通接口和高开销接口的额度；window_seconds 是窗口秒数。
    # enabled 控制中间件是否执行限流，初始化限流器本身不会拒绝任何请求。
    rate_limit_settings = RateLimitSettings(
        rate_limiter=rate_limiter,
        enabled=settings.rate_limit.enabled,
        standard_limit=settings.rate_limit.standard_limit,
        heavy_limit=settings.rate_limit.heavy_limit,
        window_seconds=settings.rate_limit.window_seconds,
    )
    logger.info(
        "rate_limiter_initialized",
        enabled=rate_limit_settings.enabled,
        backend="redis" if use_redis_limiter else "memory",
        standard_limit=rate_limit_settings.standard_limit,
        heavy_limit=rate_limit_settings.heavy_limit,
    )

    # ── Server ──
    http_server = HTTPServer(
        server_config=settings.server,
        auth_service=auth_service,
        session_manager=session_manager,
        session_config=settings.session,
        document_service=document_service,
        knowledge_base_service=knowledge_base_service,
        chunk_service=chunk_service,
        rag_service=rag_service,
        session_factory=session_factory,
        engine=engine,
        rate_limit_settings=rate_limit_settings,
        # memory 向量库为易失结构，重启后清空，需从 DB 重建；
        # pgvector 持久化则无需重建向量，只重建内存关键词索引。
        ingestion=ingestion,
        rebuild_vectors=(settings.vector_store.provider == "memory"),
        ensure_pgvector=(settings.vector_store.provider == "pgvector"),
        account_models=accounts,
        initialize_models=initialize_models,
        account_rag=runtime.rag_for,
        account_retrieval=runtime.retrieval_for,
        build_account_vectors=build_vectors,
    )
    return http_server.create()


# ── 模块级变量 ──
# 供 uvicorn.run("cmd.wire:app") 字符串引用加载。
# 通过 create_app() 统一组装，不重复初始化。
_settings: AppConfig = get_settings()
setup_logging(_settings.log)
app: FastAPI = create_app()

