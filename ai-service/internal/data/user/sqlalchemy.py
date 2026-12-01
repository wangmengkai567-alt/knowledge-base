"""通过 SQLAlchemy 读写用户记录，并转换为业务对象。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError

from internal.biz.repo import UserRepo
from internal.data.converter import user_po_to_do
from internal.data.models import UserPO
from pkg.errors.base import APIError
from pkg.errors.codes import ErrorCode

if TYPE_CHECKING:
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from internal.biz.entity import User


class SQLAlchemyUserRepo(UserRepo):
    """UserRepo 的 SQLAlchemy 实现。"""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """保存异步数据库会话工厂；每次仓储操作通过它创建独立会话。"""
        self._session_factory = session_factory

    async def create(self, user: User) -> User:
        """保存用户及密码哈希，提交并刷新后返回带数据库 ID 的用户对象。"""
        async with self._session_factory() as session:
            po = UserPO(
                username=user.username,
                email=user.email,
                nickname=user.nickname,
                password_hash=user.password_hash,
                status=user.status,
            )
            session.add(po)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                matches = (await session.execute(select(UserPO.username, UserPO.email).where(or_(
                    UserPO.username == user.username, UserPO.email == user.email,
                )))).all()
                if any(match.username == user.username for match in matches):
                    raise APIError(ErrorCode.USERNAME_EXISTS, "USERNAME_EXISTS", "用户名已被使用") from None
                if any(match.email == user.email for match in matches):
                    raise APIError(ErrorCode.EMAIL_EXISTS, "EMAIL_EXISTS", "邮箱已被使用") from None
                raise
            await session.refresh(po)
            return user_po_to_do(po)

    async def get_by_username(self, username: str) -> User | None:
        """按登录用户名查询用户。"""
        async with self._session_factory() as session:
            po = await session.scalar(select(UserPO).where(UserPO.username == username))
            return user_po_to_do(po) if po is not None else None

    async def get_by_email(self, email: str) -> User | None:
        """按邮箱查询用户；没有对应记录时返回 None。"""
        async with self._session_factory() as session:
            stmt = select(UserPO).where(UserPO.email == email)
            result = await session.execute(stmt)
            po = result.scalar_one_or_none()
            return user_po_to_do(po) if po else None

    async def get_by_id(self, user_id: int) -> User | None:
        """按用户 ID 查询；没有对应记录时返回 None。"""
        async with self._session_factory() as session:
            stmt = select(UserPO).where(UserPO.id == user_id)
            result = await session.execute(stmt)
            po = result.scalar_one_or_none()
            return user_po_to_do(po) if po else None

    async def update_last_login(self, user_id: int, login_at: datetime) -> None:
        """保存指定用户的最近登录时间并提交。"""
        async with self._session_factory() as session:
            stmt = (
                update(UserPO)
                .where(UserPO.id == user_id)
                .values(last_login_at=login_at)
            )
            await session.execute(stmt)
            await session.commit()
