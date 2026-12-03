"""W02: mất phản hồi kéo dài -> yêu cầu liên hệ (BR-09). Không suy ra nguy cơ lâm sàng; thiếu tick thuốc không tính (BR-08)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.modules.care import schedule
from src.modules.care import service as care_service
from src.modules.cases import service as cases_service
from src.modules.observation import service as observation_service

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def run(session: Session, today: date | None = None) -> int:
    """Với mỗi đợt: nếu N ngày check-in theo lịch gần nhất đều thiếu phiếu (N = theo_doi.nguong_mat_phan_hoi_ngay)
    thì mở hồ sơ `yeu_cau_lien_he` (khóa nr:{ma_dot}:{ngay}). Trả số hồ sơ mới."""
    today = today or datetime.now(TZ).date()
    created = 0
    for ep in care_service.list_active_episodes(session):
        plan = care_service.get_active_plan_internal(session, ep["ma"])
        if plan is None or not plan["noi_dung"].get("theo_doi") or ep["bat_dau_luc"] is None:
            continue
        n = int(plan["noi_dung"]["theo_doi"].get("nguong_mat_phan_hoi_ngay", 2))
        due = [d for d in schedule.checkin_dates(plan["noi_dung"], ep["bat_dau_luc"].astimezone(TZ).date(),
                                                 today - timedelta(days=1))]
        recent = due[-n:]
        if len(recent) < n:
            continue
        if all(not observation_service.has_checkin_on(session, ep["ma"], d) for d in recent):
            last = observation_service.last_response_at(session, ep["ma"])
            out = cases_service.open_from_non_response(
                session, ma_dot=ep["ma"], ngay=today,
                ly_do=f"Thiếu check-in {n} lần liên tiếp; phản hồi gần nhất: {last}")
            created += 1 if out["created"] else 0
    return created
