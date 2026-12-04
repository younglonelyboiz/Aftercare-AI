"""W04: dọn query_cache_entries hết hạn / khác version."""
from __future__ import annotations

from sqlalchemy.orm import Session

from src.modules.cache import service as cache_service


def run(session: Session) -> int:
    return cache_service.purge_expired(session)
