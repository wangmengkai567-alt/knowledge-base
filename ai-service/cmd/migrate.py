"""按数据库 URL 幂等迁移 ORM 表、入库状态与向量表。"""

from __future__ import annotations

import asyncio
import os

from sqlalchemy.ext.asyncio import create_async_engine

from internal.data.ingestion_migration import migrate_ingestion_stages
from internal.data.models import Base
from internal.data.username_migration import migrate_usernames
from internal.data.vector_store.pgvector import ensure_pgvector_schema
from internal.server.http import _drop_unused_shell_columns


# 显式更新数据库结构和旧文档阶段记录，完成后关闭数据库连接。
async def migrate() -> None:
    url = os.environ.get("AI_DATABASE__URL", "").strip()
    if not url:
        raise SystemExit("AI_DATABASE__URL must be set")

    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await migrate_usernames(conn)
        await migrate_ingestion_stages(engine)
        await _drop_unused_shell_columns(engine)
        if engine.dialect.name == "postgresql":
            await ensure_pgvector_schema(engine)
        print("Migration completed successfully")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(migrate())
