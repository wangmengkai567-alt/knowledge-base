"""生成以空行结尾的 SSE data 帧，并提供 [DONE] 结束标记。"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, AsyncIterator


def format_sse_data(data: dict | str) -> str:
    """将数据格式化为 SSE data 行。

    参数:
        data: dict（序列化为 JSON）或 str（直接输出）

    返回:
        SSE 格式字符串，如 "data: {...}\n\n"
    """
    if isinstance(data, dict):
        return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
    return f"data: {data}\n\n"


# 流结束标记
SSE_DONE = "data: [DONE]\n\n"

async def read_sse_data(lines: AsyncIterable[str]) -> AsyncIterator[str]:
    """按 SSE 空行分帧，合并同一帧中的多条 data 行。"""
    data: list[str] = []
    async for line in lines:
        if not line:
            if data:
                yield "\n".join(data)
                data.clear()
        else:
            field, _, value = line.partition(":")
            if field == "data":
                data.append(value.removeprefix(" "))
