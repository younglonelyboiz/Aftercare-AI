"""Truy vấn screening_results. Phần cần bảng `observations` (của module khác) dùng SQL thô,
không import models của observation (04 mục 5, quy tắc 2)."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from src.modules.screening.models import ScreeningResult


def get_latest_for_observation(session: Session, ma_observation: UUID) -> ScreeningResult | None:
    return session.scalar(
        select(ScreeningResult).where(ScreeningResult.ma_observation == ma_observation)
        .order_by(ScreeningResult.lan_danh_gia.desc()).limit(1)
    )


def next_round(session: Session, ma_observation: UUID) -> int:
    n = session.scalar(select(func.max(ScreeningResult.lan_danh_gia)).where(ScreeningResult.ma_observation == ma_observation))
    return 0 if n is None else n + 1


def add_result(session: Session, **kw) -> ScreeningResult:
    row = ScreeningResult(**kw)
    session.add(row)
    session.flush()
    return row


def history_for_episode(session: Session, ma_dot: UUID, exclude_observation: UUID | None = None) -> list[tuple[str, datetime]]:
    """(ket_qua, tao_luc) các lần sàng lọc trước của đợt, dùng cho R09."""
    rows = session.execute(
        text("SELECT s.ket_qua, s.tao_luc FROM screening_results s JOIN observations o ON o.ma = s.ma_observation "
             "WHERE o.ma_dot = :dot AND (:ex IS NULL OR o.ma <> :ex) ORDER BY s.tao_luc"),
        {"dot": ma_dot, "ex": exclude_observation},
    )
    return [(r[0], r[1]) for r in rows]


def observation_scope(session: Session, ma_observation: UUID) -> dict | None:
    row = session.execute(text("SELECT ma, ma_dot, ma_ke_hoach, du_lieu FROM observations WHERE ma = :m"),
                          {"m": ma_observation}).first()
    return dict(row._mapping) if row else None


def unscreened_observations(session: Session, limit: int = 100) -> list[dict]:
    """Observation chưa có screening_results (W03)."""
    rows = session.execute(
        text("SELECT o.ma, o.ma_dot, o.ma_ke_hoach, o.du_lieu FROM observations o "
             "LEFT JOIN screening_results s ON s.ma_observation = o.ma WHERE s.ma IS NULL "
             "ORDER BY o.tao_luc LIMIT :n"), {"n": limit})
    return [dict(r._mapping) for r in rows]
