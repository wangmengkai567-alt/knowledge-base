"""登录账号的模型配置；API Key 只接收，不出现在读接口。"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator

from internal.biz.tool_types import ToolError
from internal.biz.web_access import normalize_public_url

CloudProvider = Literal["openai", "aliyun", "deepseek", "tencent", "zhipu"]
ModelName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]


class Endpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = Field(max_length=2048)
    model: ModelName
    api_key: SecretStr | None = Field(default=None, max_length=2048, exclude=True)

    def credential(self) -> str:
        if self.api_key is None:
            raise ValueError("模型 API Key 未配置")
        return self.api_key.get_secret_value()

    @field_validator("base_url")
    @classmethod
    def public_https(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("https://") or "?" in value or "#" in value:
            raise ValueError("API 地址必须为不带查询参数或片段的 HTTPS 地址")
        try:
            return normalize_public_url(value).rstrip("/")
        except ToolError:
            raise ValueError("API 地址必须为公开 HTTPS 地址") from None


class ChatSettings(Endpoint):
    provider: CloudProvider
    context_tokens: int = Field(default=32768, ge=4096, le=1_000_000)


class EmbeddingSettings(Endpoint):
    provider: CloudProvider
    dimension: int = Field(ge=1, le=4096)
    send_dimensions: bool = False


class RerankSettings(Endpoint):
    provider: Literal["qwen", "zhipu"]


class ModelSettingsWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chat: ChatSettings
    embedding: EmbeddingSettings
    rerank: RerankSettings | None = None


class ModelSettingsView(BaseModel):
    chat: ChatSettings | None = None
    embedding: EmbeddingSettings | None = None
    rerank: RerankSettings | None = None
