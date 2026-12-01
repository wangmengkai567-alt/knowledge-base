"""登录用户名的规范化，以及旧账号迁移使用的命名规则。"""

from __future__ import annotations

from unicodedata import normalize

USERNAME_MAX_LENGTH = 64
_SEPARATORS = "._-"


def _normalize(value: str) -> str:
    return normalize("NFKC", value.strip()).casefold()


def _valid_character(char: str) -> bool:
    return char.isalnum() or char in _SEPARATORS


def validate_username(value: str) -> str:
    """用户名不区分大小写，可使用文字、数字、点、连字符和下划线。"""
    username = _normalize(value)
    if not 1 <= len(username) <= USERNAME_MAX_LENGTH or not all(map(_valid_character, username)):
        raise ValueError("用户名须为 1–64 个字符，只能包含文字、数字、点、连字符和下划线")
    if not any(char.isalnum() for char in username):
        raise ValueError("用户名至少包含一个文字或数字")
    return username


def username_from_email(email: str, user_id: int) -> str:
    """从旧注册邮箱的本地部分生成用户名；不可用字符统一转换为连字符。"""
    local_part = _normalize(email.rpartition("@")[0])
    candidate = "".join(char if _valid_character(char) else "-" for char in local_part)
    return candidate.strip(_SEPARATORS)[:USERNAME_MAX_LENGTH] or f"user-{user_id}"
