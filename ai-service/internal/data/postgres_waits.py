"""对问答中的慢 SQL 采集 PostgreSQL 等待事件。"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from contextvars import Context
from dataclasses import dataclass
from time import monotonic
from typing import TYPE_CHECKING

from asyncpg import InterfaceError, PostgresError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.engine import URL

    from internal.biz.run_timing import RunTiming


_SAMPLE_INTERVAL = 1.0
_SAMPLE_TIMEOUT = 1.0
_ACTIVE_WAITS = text("""
    SELECT pid, wait_event_type, wait_event
    FROM pg_stat_activity
    WHERE pid = ANY(CAST(:pids AS integer[])) AND state = 'active'
""")


@dataclass
class _ActiveStatement:
    timing: RunTiming
    started: float


class PostgresWaitSampler:
    """每个会话工厂共享一个采样任务，用独立连接查询活跃 SQL。"""

    def __init__(self, url: URL) -> None:
        # 业务连接池耗尽时仍能采样。NullPool 在采样结束时释放连接。
        self._engine = create_async_engine(url, poolclass=NullPool)
        self._statements: dict[int, _ActiveStatement] = {}
        self._task: asyncio.Task[None] | None = None

    @contextmanager
    def watch(self, pid: int, timing: RunTiming) -> Iterator[None]:
        self._statements[pid] = _ActiveStatement(timing, monotonic())
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._sample_while_active(), context=Context())
        try:
            yield
        finally:
            del self._statements[pid]

    async def _sample_while_active(self) -> None:
        while self._statements:
            await asyncio.sleep(_SAMPLE_INTERVAL)
            cutoff = monotonic() - _SAMPLE_INTERVAL
            slow = {pid: stmt for pid, stmt in self._statements.items() if stmt.started <= cutoff}
            if slow:
                await self._sample(slow)

    async def _sample(self, slow: dict[int, _ActiveStatement]) -> None:
        try:
            async with asyncio.timeout(_SAMPLE_TIMEOUT), self._engine.connect() as connection:
                rows = (await connection.execute(_ACTIVE_WAITS, {"pids": list(slow)})).all()
        except (OSError, InterfaceError, PostgresError, SQLAlchemyError):
            # 采样连不上数据库时只登记一次失败，不影响用户查询。
            for timing in {stmt.timing for pid, stmt in slow.items() if self._statements.get(pid) is stmt}:
                timing.database_wait_sampling_errors += 1
            return

        for pid, wait_type, wait_event in rows:
            stmt = slow[pid]
            # SQL 在采样返回前结束时，PID 可能已被同一连接上的下一条 SQL 使用。
            if self._statements.get(pid) is stmt:
                stmt.timing.database_waits[wait_type, wait_event] += 1
