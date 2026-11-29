"""根据数据库配置创建异步引擎和会话工厂；SQLite 不传入连接池容量参数。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from internal.biz.run_timing import active_run_timing, measure_latency
from internal.data.postgres_waits import PostgresWaitSampler

if TYPE_CHECKING:
    from asyncpg import Connection
    from sqlalchemy.engine import Result
    from sqlalchemy.ext.asyncio import AsyncEngine
    from sqlalchemy.sql import Executable

    from internal.conf.config import DatabaseConfig


def create_engine(config: DatabaseConfig) -> AsyncEngine:
    """按 config.url 创建异步引擎；非 SQLite 连接设置 pool_size 和 max_overflow。"""
    engine_kwargs: dict = {"echo": config.echo}

    # SQLite 不用连接池参数
    if not config.url.startswith("sqlite"):
        engine_kwargs["pool_size"] = config.pool_size
        engine_kwargs["max_overflow"] = config.pool_size

    return create_async_engine(config.url, **engine_kwargs)


class _TimedSession(AsyncSession):
    """在问答中分别计量连接获取与 SQL 往返。"""

    def __init__(self, *, wait_sampler: PostgresWaitSampler | None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._wait_sampler = wait_sampler

    async def execute(self, statement: Executable, *args: Any, **kwargs: Any) -> Result:
        timing = active_run_timing.get()
        if timing is None:
            return await super().execute(statement, *args, **kwargs)

        with measure_latency("database_connection"):
            connection = await self.connection(bind_arguments=kwargs.get("bind_arguments"))

        if self._wait_sampler is None:
            with measure_latency("database_sql"):
                return await super().execute(statement, *args, **kwargs)

        driver = cast("Connection", (await connection.get_raw_connection()).driver_connection)
        with measure_latency("database_sql"), self._wait_sampler.watch(driver.get_server_pid(), timing):
            return await super().execute(statement, *args, **kwargs)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """创建独立会话，提交后保留已加载属性。"""
    sampler = PostgresWaitSampler(engine.url) if engine.dialect.driver == "asyncpg" else None
    return async_sessionmaker(engine, class_=_TimedSession, expire_on_commit=False, wait_sampler=sampler)
