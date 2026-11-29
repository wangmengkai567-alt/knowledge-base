"""增量读取最终答案中的完整条目，并用正式答案的规则核验引用。"""

from __future__ import annotations

import json
from contextvars import ContextVar
from typing import TYPE_CHECKING

from pydantic import ValidationError

from internal.biz.answer_rendering import AnswerEvidenceError, render_answer
from internal.biz.tool_types import MAX_ANSWER_CLAIMS, AnswerClaim, AnswerPayload

if TYPE_CHECKING:
    from collections.abc import Callable

    from internal.biz.evidence import EvidenceFragment


active_answer_delta: ContextVar[Callable[[str], None] | None] = ContextVar("active_answer_delta", default=None)


class AnswerClaimStream:
    """逐条发布已通过引用校验的正文，完整响应仍由问答编排校验。"""

    def __init__(self, evidence: dict[str, EvidenceFragment], emit: Callable[[str], None]) -> None:
        self._evidence = evidence
        self._emit = emit
        self._decoder = json.JSONDecoder()
        self._buffer = ""
        self._cursor = 0
        self._reading_claims = False
        self._finished = False
        self._count = 0

    def feed(self, delta: str) -> None:
        if self._finished:
            return
        self._buffer += delta
        try:
            if not self._reading_claims:
                self._find_claims()
            if self._reading_claims:
                self._read_claims()
        except json.JSONDecodeError:
            # 当前片段可能切在字符串或对象中间，下一个增量到达后从同一位置继续。
            return
        except (ValidationError, AnswerEvidenceError):
            self._finished = True

    def _skip_space(self, pos: int) -> int:
        while pos < len(self._buffer) and self._buffer[pos] in " \t\r\n":
            pos += 1
        return pos

    def _find_claims(self) -> None:
        if not self._cursor:
            start = self._skip_space(0)
            if start == len(self._buffer):
                return
            if self._buffer[start] != "{":
                self._finished = True
                return
            self._cursor = start + 1
        while (start := self._skip_space(self._cursor)) < len(self._buffer):
            if self._buffer[start] != '"':
                self._finished = True
                return
            key, end = self._decoder.raw_decode(self._buffer, start)
            colon = self._skip_space(end)
            if colon == len(self._buffer):
                return
            if self._buffer[colon] != ":":
                self._finished = True
                return
            value = self._skip_space(colon + 1)
            if value == len(self._buffer):
                return
            if key == "claims":
                self._reading_claims = self._buffer[value] == "["
                self._finished = not self._reading_claims
                self._cursor = value + 1
                return
            _, end = self._decoder.raw_decode(self._buffer, value)
            separator = self._skip_space(end)
            if separator == len(self._buffer):
                return
            if self._buffer[separator] != ",":
                self._finished = True
                return
            self._cursor = separator + 1

    def _read_claims(self) -> None:
        while (start := self._skip_space(self._cursor)) < len(self._buffer):
            if self._buffer[start] != "{" or self._count == MAX_ANSWER_CLAIMS:
                self._finished = True
                return
            obj, end = self._decoder.raw_decode(self._buffer, start)
            separator = self._skip_space(end)
            if separator == len(self._buffer):
                return
            delimiter = self._buffer[separator]
            if delimiter not in ",]":
                self._finished = True
                return
            claim = AnswerClaim.model_validate(obj)
            rendered = render_answer(AnswerPayload(status="answered", claims=[claim], missing=[]), self._evidence)
            self._cursor = separator + 1
            self._count += 1
            self._emit(rendered.answer)
            if delimiter == "]":
                self._finished = True
                return
