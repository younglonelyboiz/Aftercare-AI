"""Client Redis dùng chung, khởi tạo lười."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from src.core.config import get_settings


@lru_cache
def get_redis() -> Any | None:
    url = get_settings().REDIS_URL
    if not url:
        return None
    try:
        import redis as redis_lib
    except ImportError:
        return None
    return redis_lib.Redis.from_url(url, decode_responses=True)
