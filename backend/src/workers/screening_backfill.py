"""W03: sàng lọc bù các observation chưa có screening_results."""
from __future__ import annotations

from sqlalchemy.orm import Session

from src.modules.screening import service as screening_service


def run(session: Session, limit: int = 100) -> int:
    return screening_service.backfill_missing(session, limit)
