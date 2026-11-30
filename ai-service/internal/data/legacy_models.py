"""Build the one-time import from the models used by the previous deployment."""

from __future__ import annotations

from pydantic import ValidationError

from api.openapi.schemas.model_settings import ModelSettingsWrite


def legacy_model_settings(settings) -> ModelSettingsWrite:
    chat, embedding, rerank = settings.llm, settings.embedding, settings.reranker
    payload = {
        "chat": {
            "provider": chat.provider, "base_url": chat.base_url, "model": chat.chat_model,
            "api_key": chat.api_key, "context_tokens": settings.token_budget.context_capacity,
        },
        "embedding": {
            "provider": embedding.provider, "base_url": embedding.base_url,
            "model": embedding.model, "dimension": embedding.dimension,
            # Older deployments could use the chat key for the embedding API.
            "api_key": embedding.api_key or chat.api_key,
            "send_dimensions": embedding.provider == "zhipu" and embedding.model.startswith("embedding-3"),
        },
    }
    if settings.rag.rerank_enabled:
        payload["rerank"] = {
            "provider": rerank.provider, "base_url": rerank.base_url, "model": rerank.model,
            "api_key": rerank.api_key or (chat.api_key if rerank.provider == chat.provider == "zhipu" else ""),
        }
    try:
        return ModelSettingsWrite.model_validate(payload)
    except ValidationError:
        raise ValueError("旧模型配置无法导入，请检查部署中的模型类型、接口和维度") from None
