"""
internal/data/llm/openai_patch.py — OpenAI 兼容 LLM 实现

基于 httpx 调用 OpenAI-compatible API（DeepSeek / OpenAI / Ollama）。
在配置的 base_url 后追加 /chat/completions。
"""

from __future__ import annotations

from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx

from internal.biz.entity import ChatResult
from internal.biz.repo import LLMProvider
from internal.biz.tool_types import ToolCall
from pkg.errors.base import LLMError
from pkg.errors.codes import ErrorCode


class OpenAILLM(LLMProvider):
    """OpenAI 兼容 LLM — 通过 httpx 调用 /v1/chat/completions。"""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        timeout: int = 60,
    ) -> None:
        """配置对话接口、默认温度和最大输出 token 数；timeout 单位为秒。"""
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def aclose(self) -> None:
        """关闭共享的模型 HTTP 客户端。"""
        if self._client is not None:
            client, self._client = self._client, None
            await client.aclose()

    @property
    def model_name(self) -> str:
        """返回模型请求使用的模型标识。"""
        return self._model

    @property
    def supports_native_tools(self) -> bool:
        # 只有此模型名启用本适配器的原生工具能力；其他模型由调用前检查拒绝。
        """判断配置模型是否在本适配器已支持的原生工具调用范围内。"""
        return self._model == "qwen3.8-flash"

    # 发起普通对话请求，返回正文和模型报告的用量。
    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> ChatResult:
        return await self._complete(messages, temperature, max_tokens)

    # 请求符合答案 Schema 的最终响应，供问答流程校验和发布。
    async def generate_answer(
        self,
        messages: list[dict],
        *,
        response_format: dict,
        temperature: float | None = None,
        max_tokens: int = 2048,
    ) -> ChatResult:
        return await self._complete(messages, temperature, max_tokens, response_format=response_format)

    # 将可用工具交给模型，由模型提出下一步调用。
    async def generate_with_tools(
        self,
        messages: list[dict],
        tools: list[dict],
        *,
        tool_choice: str = "auto",
        temperature: float | None = None,
        max_tokens: int = 2048,
    ) -> ChatResult:
        if not self.supports_native_tools:
            raise LLMError(
                reason="TOOL_CALLING_UNSUPPORTED", message="当前模型未确认原生工具调用能力"
            )
        if not tools or tool_choice not in ("auto", "required"):
            raise LLMError(reason="INVALID_TOOL_REQUEST", message="工具定义或调用方式无效")
        return await self._complete(
            messages, temperature, max_tokens, tools=tools, tool_choice=tool_choice
        )

    # 统一发送模型请求，并将响应或请求错误转换为项目内部的结果类型。
    async def _complete(
        self,
        messages: list[dict],
        temperature: float | None,
        max_tokens: int | None,
        *,
        tools: list[dict] | None = None,
        tool_choice: str = "auto",
        response_format: dict | None = None,
    ) -> ChatResult:
        payload = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self._temperature,
            "max_tokens": max_tokens if max_tokens is not None else self._max_tokens,
        }
        if tools:
            # 工具阶段关闭思考输出和并行调用，保持调用协议明确。
            payload.update(
                tools=tools, tool_choice=tool_choice,
                parallel_tool_calls=False, enable_thinking=False,
            )
        if response_format is not None:
            payload.update(response_format=response_format, enable_thinking=False)
        try:
            if self._client is None:
                # 模型接口逐次使用 Bearer 鉴权，连接复用时仍隔离上游 Cookie。
                cookies = CookieJar(policy=DefaultCookiePolicy(allowed_domains=()))
                self._client = httpx.AsyncClient(timeout=self._timeout, cookies=cookies)
            response = await self._client.post(
                f"{self._base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            if response.status_code != 200:
                # 不把供应商响应原文（可能回显私有提示或密钥）放进错误或日志。
                raise LLMError(
                    reason=("LLM_AUTHORIZATION_FAILED" if response.status_code in (401, 403)
                            else "LLM_RATE_LIMITED" if response.status_code == 429
                            else "LLM_DEPENDENCY_ERROR"),
                    message=f"LLM API 返回 HTTP {response.status_code}",
                )
            data = response.json()
            reported = data.get("usage") if isinstance(data, dict) else None
            keys = ("prompt_tokens", "completion_tokens", "total_tokens")
            known = isinstance(reported, dict) and all(type(reported.get(key)) is int and reported[key] >= 0 for key in keys)
            # 工具问答必须取得实际消耗，不能用估算值替代供应商的结算数据。
            if (tools or response_format is not None) and not known:
                raise LLMError(reason="LLM_USAGE_UNKNOWN", message="模型未返回完整实际用量")
            try:
                return self._parse_result(data, tools, tool_choice, require_usage=response_format is not None)
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                # 错误输出也必须保留已发生的消耗，不重试或修复输出。
                raise LLMError(reason="INVALID_LLM_RESPONSE", message="模型响应结构无效",
                               metadata={"reported_usage": {key: reported[key] for key in keys}} if known else {}) from exc
        except httpx.TimeoutException as exc:
            raise LLMError(
                code=ErrorCode.LLM_TIMEOUT, reason="LLM_TIMEOUT", message="模型请求超时"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(reason="LLM_DEPENDENCY_ERROR", message="模型服务连接失败") from exc
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMError(reason="INVALID_LLM_RESPONSE", message="模型响应结构无效") from exc

    # 校验模型返回的正文、工具调用和用量是否一致，再构造统一对话结果。
    def _parse_result(
        self, data: dict, tools: list[dict] | None, tool_choice: str, *, require_usage: bool = False,
    ) -> ChatResult:
        if not isinstance(data, dict) or not isinstance(data.get("choices"), list):
            raise ValueError("missing choices")
        choice = data["choices"][0]
        if not isinstance(choice, dict) or not isinstance(choice.get("message"), dict):
            raise ValueError("invalid message")
        message = choice["message"]
        content = message.get("content")
        content = "" if content is None else content
        if not isinstance(content, str):
            raise ValueError("invalid content")
        raw_calls = message.get("tool_calls")
        raw_calls = [] if raw_calls is None else raw_calls
        if not isinstance(raw_calls, list):
            raise ValueError("invalid tool_calls")
        calls = []
        for raw in raw_calls:
            if not isinstance(raw, dict) or not isinstance(raw.get("function"), dict):
                raise ValueError("invalid function call")
            function = raw["function"]
            values = (raw["id"], function["name"], function["arguments"])
            if raw["type"] != "function" or not all(isinstance(v, str) and v for v in values):
                raise ValueError("invalid function call")
            calls.append(ToolCall(*values))
        if len({call.id for call in calls}) != len(calls):
            raise ValueError("duplicate call id")
        # 结束原因必须与实际内容匹配，防止漏接工具调用或接受不完整响应。
        finish = choice.get("finish_reason")
        if bool(calls) != (finish == "tool_calls"):
            raise ValueError("tool_calls and finish_reason disagree")
        if calls and (not tools or tool_choice == "none"):
            raise ValueError("unexpected tool call")
        if tools and tool_choice == "required" and not calls:
            raise ValueError("required tool call missing")
        if not content and not calls:
            raise ValueError("empty response")
        usage = data.get("usage")
        if (tools or require_usage or usage is not None) and not isinstance(usage, dict):
            raise ValueError("invalid or missing usage")
        usage = {} if usage is None else usage
        counts = [usage.get(key, 0) for key in ("prompt_tokens", "completion_tokens", "total_tokens")]
        if not all(type(count) is int and count >= 0 for count in counts):
            raise ValueError("invalid usage")
        if (tools or require_usage) and (any(key not in usage for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
                      or counts[2] != counts[0] + counts[1]):
            raise ValueError("incomplete usage")
        return ChatResult(
            content=content, model=data.get("model", self._model),
            prompt_tokens=counts[0], completion_tokens=counts[1], total_tokens=counts[2],
            tool_calls=calls, finish_reason=finish,
        )
