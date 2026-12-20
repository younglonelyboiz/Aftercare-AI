"""Xác thực và ngữ cảnh quyền (A02 dùng chung).

`AuthContext` là đối tượng giá trị đi xuyên suốt pipeline AI: mọi tool nhận nó
và tự kiểm tra quyền, không tin tham số đến từ template hay LLM (C4-CODE mục 2).

Gồm băm mật khẩu, JWT và dependency `get_ctx` cho FastAPI.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Literal
from uuid import UUID

import jwt
from fastapi import HTTPException, Request
from starlette.requests import HTTPConnection

from src.core.config import get_settings

Role = Literal["benh_nhan", "dieu_duong", "bac_si", "quan_tri_vien"]


@dataclass(frozen=True)
class AuthContext:
    user_id: UUID
    role: Role
    patient_id: UUID | None = None
    ma_dot: UUID | None = None  # đợt chăm sóc đang mở của phiên
    quyen_bo_sung: tuple[str, ...] = ()


# --- Băm mật khẩu (PBKDF2-SHA256, tương thích bản cũ) ---
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000).hex()
    return f"pbkdf2_sha256$600000${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, rounds, salt, digest = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(rounds)).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, TypeError):
        return False


# --- JWT ---
def encode_jwt(claims: dict, expires_hours: int | None = None) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(hours=expires_hours or s.SESSION_HOURS)
    return jwt.encode({**claims, "exp": exp}, s.JWT_SECRET, algorithm=s.JWT_ALGORITHM)


def decode_jwt(token: str) -> dict:
    s = get_settings()
    try:
        return jwt.decode(token, s.JWT_SECRET, algorithms=[s.JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ.") from exc


SESSION_COOKIE = "aftercare_session"

# Hook tra DB, do module identity đăng ký lúc khởi động (core không import module nghiệp vụ).
# Nhận AuthContext dựng từ token, trả AuthContext đã làm mới (đợt đang mở) hoặc raise 401.
_resolver: Callable[[AuthContext], AuthContext] | None = None


def set_ctx_resolver(fn) -> None:
    global _resolver
    _resolver = fn


def _token(conn: HTTPConnection) -> str | None:
    """Bearer token ở header hoặc cookie phiên. Dùng chung cho HTTP và WebSocket (trình duyệt gửi cookie
    khi bắt tay WebSocket nhưng không đặt được header Authorization)."""
    header = conn.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:]
    return conn.cookies.get(SESSION_COOKIE)


def ctx_from_claims(c: dict) -> AuthContext:
    return AuthContext(
        user_id=UUID(c["sub"]),
        role=c["role"],
        patient_id=UUID(c["patient_id"]) if c.get("patient_id") else None,
        ma_dot=UUID(c["ma_dot"]) if c.get("ma_dot") else None,
        quyen_bo_sung=tuple(c.get("quyen_bo_sung", ())),
    )


def ctx_from_connection(conn: HTTPConnection) -> AuthContext:
    """Dựng AuthContext từ Bearer token hoặc cookie phiên của request HTTP hay WebSocket.

    Nếu đã đăng ký resolver (identity), tra DB: tài khoản còn hoạt động, quyền và đợt đang mở
    lấy theo DB chứ không tin claims cũ trong token. Sai/thiếu phiên: raise HTTPException 401
    (hoặc lỗi Unauthorized của resolver). Hàm sync (resolver tra DB): từ code async hãy chạy trong threadpool.
    """
    token = _token(conn)
    if not token:
        raise HTTPException(401, "Vui lòng đăng nhập.")
    try:
        ctx = ctx_from_claims(decode_jwt(token))
    except (KeyError, ValueError, TypeError) as exc:  # token ký đúng nhưng thiếu/sai claims
        raise HTTPException(401, "Phiên đăng nhập không hợp lệ.") from exc
    return _resolver(ctx) if _resolver is not None else ctx


def get_ctx(request: Request) -> AuthContext:
    """Dependency FastAPI cho route HTTP (xem ctx_from_connection)."""
    return ctx_from_connection(request)
