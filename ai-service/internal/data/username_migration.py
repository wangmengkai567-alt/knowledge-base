"""为使用邮箱登录的旧用户添加独立、唯一的登录用户名。"""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING

from sqlalchemy import inspect, text

from internal.biz.usernames import USERNAME_MAX_LENGTH, username_from_email

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection
    from sqlalchemy.ext.asyncio import AsyncConnection


def _has_username_column(connection: Connection) -> bool:
    return any(col["name"] == "username" for col in inspect(connection).get_columns("users"))


def _available_username(
    base: str, user_id: int, used: set[str], natural_names: set[str],
) -> str:
    """邮箱前缀冲突时加账号 ID，给尚未处理的自然用户名保留优先权。"""
    if base not in used:
        return base
    for attempt in count():
        suffix = f"-{user_id}-{attempt}" if attempt else f"-{user_id}"
        candidate = base[:USERNAME_MAX_LENGTH-len(suffix)] + suffix
        if candidate not in used and candidate not in natural_names:
            return candidate
    raise AssertionError("无法生成未占用的用户名")


async def migrate_usernames(connection: AsyncConnection) -> None:
    """在启动或显式迁移时添加用户名，重跑保留已分配的用户名。"""
    is_postgres = connection.dialect.name == "postgresql"
    if is_postgres:
        await connection.execute(text("SELECT pg_advisory_xact_lock(-168501002)"))
    if not await connection.run_sync(_has_username_column):
        # SQLite 要求给旧表新增的 NOT NULL 列提供默认值。
        await connection.execute(text(
            f"ALTER TABLE users ADD COLUMN username VARCHAR({USERNAME_MAX_LENGTH}) NOT NULL DEFAULT ''"
        ))
        if is_postgres:
            await connection.execute(text("ALTER TABLE users ALTER COLUMN username DROP DEFAULT"))

    rows = (await connection.execute(text("SELECT id, email FROM users WHERE username = '' ORDER BY id"))).all()
    if rows:
        used = set(await connection.scalars(text("SELECT username FROM users WHERE username <> ''")))
        pending = [(row.id, username_from_email(row.email, row.id)) for row in rows]
        natural_names = {base for _, base in pending}
        changes = []
        for user_id, base in pending:
            name = _available_username(base, user_id, used, natural_names)
            used.add(name)
            changes.append({"id": user_id, "username": name})
        await connection.execute(text("UPDATE users SET username=:username WHERE id=:id"), changes)
    await connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_username ON users (username)"))
