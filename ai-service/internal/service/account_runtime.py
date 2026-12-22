"""Build retrieval and answer services from the authenticated account's settings."""

from __future__ import annotations

import json
from dataclasses import replace
from functools import lru_cache
from typing import TYPE_CHECKING

from internal.biz.answer_run import RunLimits
from internal.biz.rag import RAGBiz
from internal.biz.retrieval import RetrievalBiz
from internal.biz.token_budget import InputBudget
from internal.biz.tool_model import ToolModel
from internal.biz.tools import ReadOnlyToolExecutor
from internal.data.embedding.cache import CachedEmbeddingProvider
from internal.data.embedding.openai import OpenAIEmbedding
from internal.data.llm.openai_patch import OpenAILLM
from internal.data.reranker.factory import create_reranker
from internal.data.retriever.factory import create_retriever
from internal.data.token_counter import ModelTokenCounter
from internal.data.vector_store.memory import InMemoryVectorStore
from internal.data.vector_store.pgvector import PGVectorStore
from internal.data.web.access import PublicWeb
from internal.data.web.html_reader import HTMLPageReader
from internal.data.web.tavily import TavilySearch
from internal.service.rag import RAGService
from internal.service.retrieval import RetrievalService
from pkg.errors.base import APIError
from pkg.errors.codes import ErrorCode

if TYPE_CHECKING:
    from internal.data.model_settings import AccountModels


class UTF8TokenEstimate:
    """Conservative request estimate for OpenAI-compatible models with an unknown tokenizer."""

    @staticmethod
    def count_text(text: str) -> int:
        return len(text.encode("utf-8"))

    @staticmethod
    def render_request(messages: list[dict], tools: list[dict]) -> str:
        return json.dumps({"messages": messages, "tools": tools}, ensure_ascii=False, separators=(",", ":"))


class AccountRuntime:
    def __init__(
        self, config, accounts, sessions, keyword_store, chunks, documents, knowledge_bases,
        chunker, prompt_manager, run_store,
    ) -> None:
        self._config = config
        self._accounts = accounts
        self._sessions = sessions
        self._keyword_store = keyword_store
        self._chunks = chunks
        self._documents = documents
        self._knowledge_bases = knowledge_bases
        self._chunker = chunker
        self._prompts = prompt_manager
        self._run_store = run_store
        self._memory_vectors: dict[str, InMemoryVectorStore] = {}
        self._embedding = lru_cache(maxsize=128)(self._create_embedding)
        self._qwen_counter: ModelTokenCounter | None = None

    def _create_embedding(self, base_url, key, model, dimension, request_dimensions):
        return CachedEmbeddingProvider(OpenAIEmbedding(
            base_url=base_url, api_key=key, model=model, dimension=dimension,
            timeout=self._config.embedding.timeout, request_dimensions=request_dimensions, public_only=True,
        ))

    def embedding_binding(self, account: AccountModels, write_session=None):
        configured = account.settings.embedding
        provider = self._embedding(
            configured.base_url, configured.credential(), configured.model,
            configured.dimension, configured.send_dimensions,
        )
        if self._config.vector_store.provider == "pgvector":
            index = PGVectorStore(self._sessions, dimension=configured.dimension,
                                  generation=account.generation, write_session=write_session)
        else:
            index = self._memory_vectors.get(account.generation)
            if index is None:
                index = self._memory_vectors[account.generation] = InMemoryVectorStore()
        return provider, index

    async def embedding_for(self, user_id: int):
        account = await self._accounts.load(user_id)
        if account is None:
            return None
        return self.embedding_binding(account)

    async def rebuild(self, account, document_ids, embedding_biz, session):
        provider, index = self.embedding_binding(account, write_session=session)
        try:
            # Validate the endpoint and dimensions even when the account has no saved documents.
            await provider.embed(["Embedding connection check."])
            for document_id in document_ids:
                await embedding_biz.rebuild_vectors(document_id, provider, index)
        except BaseException as exc:
            if isinstance(index, InMemoryVectorStore):
                self._memory_vectors.pop(account.generation, None)
            if isinstance(exc, APIError):
                message = exc.message if exc.reason in {
                    "EMBEDDING_API_ERROR", "EMBEDDING_DIMENSION_MISMATCH", "EMBEDDING_TIMEOUT",
                } else "Embedding 服务连接或响应校验失败"
                raise APIError(code=ErrorCode.INVALID_REQUEST, reason=exc.reason, message=message) from None
            raise

    def _retrieval(self, account: AccountModels, *, use_rerank: bool) -> RetrievalBiz:
        settings = self._config.rag
        embedding, index = self.embedding_binding(account)
        reranker = None
        if use_rerank and account.settings.rerank is not None:
            config = account.settings.rerank
            reranker = create_reranker(
                provider=config.provider, base_url=config.base_url, model=config.model,
                api_key=config.credential(), timeout=self._config.reranker.timeout,
                public_only=True,
            )
        retriever = create_retriever(
            strategy=settings.retriever_provider, vector_store=index, keyword_store=self._keyword_store,
            rrf_k=settings.rrf_k, candidate_multiplier=settings.rrf_candidate_multiplier,
        )
        return RetrievalBiz(
            embedding_provider=embedding, retriever=retriever, chunk_repo=self._chunks,
            document_repo=self._documents, reranker=reranker, rerank_enabled=reranker is not None,
            min_relevance=settings.min_relevance, query_expand_enabled=settings.query_expand_enabled,
            max_query_variants=settings.max_query_variants, rrf_k=settings.rrf_k,
        )

    async def retrieval_for(self, user_id: int) -> RetrievalService:
        account = await self._accounts.require(user_id)
        return RetrievalService(retrieval_biz=self._retrieval(
            account, use_rerank=self._config.rag.rerank_enabled,
        ))

    def prepare_default_tokenizer(self) -> None:
        """服务就绪前加载默认模型的本地分词器，避免首个请求承担初始化开销。"""
        if self._config.llm.chat_model == "qwen3.8-flash":
            self._qwen_tokenizer()

    def _qwen_tokenizer(self) -> ModelTokenCounter:
        if self._qwen_counter is None:
            config = self._config.token_budget
            self._qwen_counter = ModelTokenCounter(
                config.tokenizer_dir, model="qwen3.8-flash", tokenizer_ref=config.tokenizer_ref,
            )
        return self._qwen_counter

    def _budget(self, model: str, context_tokens: int) -> InputBudget:
        config = self._config.token_budget
        if model == "qwen3.8-flash":
            counter = self._qwen_tokenizer()
            reference = config.tokenizer_ref
            measurement = "model_tokenizer_estimate"
        else:
            counter = UTF8TokenEstimate()
            reference = "utf8-json-v1"
            measurement = "utf8_request_estimate"
        limits = config.limits()
        return InputBudget(
            model=model, counter=counter, render_request=counter.render_request, tokenizer_ref=reference,
            limits=replace(limits, context_capacity=min(context_tokens, limits.context_capacity)),
            safety_ratio=config.safety_ratio, fixed_reserve_tokens=config.fixed_reserve_tokens,
            measurement=measurement,
        )

    async def rag_for(self, user_id: int) -> tuple[RAGService, OpenAILLM]:
        account = await self._accounts.require(user_id)
        chat = account.settings.chat
        settings = self._config
        budget = self._budget(chat.model, chat.context_tokens)
        llm = OpenAILLM(
            base_url=chat.base_url, api_key=chat.credential(), model=chat.model,
            temperature=settings.llm.temperature, max_tokens=settings.llm.max_tokens,
            timeout=settings.llm.timeout, public_only=True, native_tools=True,
        )
        rerank_available = settings.rag.rerank_enabled and account.settings.rerank is not None
        executor = ReadOnlyToolExecutor(
            retrieval=self._retrieval(account, use_rerank=rerank_available),
            kb_repo=self._knowledge_bases, chunk_repo=self._chunks,
            web=PublicWeb(
                search=TavilySearch(
                    api_key=settings.tavily.api_key, timeout=settings.tavily.timeout,
                    search_limit=settings.tavily.search_limit, counter=budget.counter,
                    summary_tokens=settings.token_budget.summary_tokens,
                ),
                reader=HTMLPageReader(timeout=settings.web_reader.timeout),
            ),
            budget=budget, context_window=settings.rag.context_window, document_repo=self._documents,
            chunker=self._chunker, timeout=settings.tools.timeout,
        )
        tool_service = ToolModel(executor, llm, budget, model_timeout=settings.llm.timeout)
        rag_biz = RAGBiz(
            model=tool_service, prompt_manager=self._prompts, budget=budget,
            default_rag_template=settings.prompt.default_rag_template,
            limits=RunLimits(total_tokens=settings.token_budget.total_tokens),
        )
        return (RAGService(rag_biz, self._run_store, rerank_available=rerank_available,
                           rerank_default=settings.rag.rerank_default), llm)
