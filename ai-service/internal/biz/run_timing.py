"""记录一次问答中各阶段实际占用的墙钟时间。"""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from time import perf_counter_ns
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Iterator


LatencyStage = Literal[
    "initial_model", "exploration_model", "database", "embedding", "embedding_provider",
    "recall", "rerank", "material_preparation", "material_packing", "tool_execution",
    "final_model", "citation_check", "database_connection", "database_sql", "budget_measurement",
]


@dataclass
class _Span:
    start: int
    end: int | None = None


class RunTiming:
    def __init__(self) -> None:
        self.spans: dict[LatencyStage, list[_Span]] = {}
        self.database_waits: Counter[tuple[str | None, str | None]] = Counter()
        self.database_wait_sampling_errors = 0

    def database_wait_summary(self) -> dict:
        """按 PostgreSQL 等待类型和事件汇总活跃 SQL 的采样次数。"""
        return {
            "samples": [
                {"wait_event_type": wait_type, "wait_event": wait_event, "count": count}
                for (wait_type, wait_event), count in self.database_waits.most_common()
            ],
            "sampling_errors": self.database_wait_sampling_errors,
        }

    def summary(self) -> dict[str, dict[str, int | float]]:
        """同一阶段的并行区间只计算一次，仍记录实际调用次数。"""
        now = perf_counter_ns()
        timings: dict[str, dict[str, int | float]] = {}
        for stage, spans in self.spans.items():
            end = elapsed = 0
            for span in spans:  # 按进入阶段的先后顺序登记。
                stop = span.end if span.end is not None else now
                elapsed += max(0, stop - max(end, span.start))
                end = max(end, stop)
            timings[stage] = {"elapsed_ms": round(elapsed / 1_000_000, 3), "calls": len(spans)}
        return timings


active_run_timing: ContextVar[RunTiming | None] = ContextVar("active_run_timing", default=None)


@contextmanager
def measure_latency(stage: LatencyStage) -> Iterator[None]:
    timing = active_run_timing.get()
    if timing is None:
        yield
        return
    span = _Span(perf_counter_ns())
    timing.spans.setdefault(stage, []).append(span)
    try:
        yield
    finally:
        span.end = perf_counter_ns()
