"""W01: nhắc thuốc / check-in theo kế hoạch (BR-07: nhắc thuốc độc lập với check-in)."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.modules.care import schedule
from src.modules.care import service as care_service
from src.modules.identity import service as identity_service
from src.modules.notifications import service as notifications_service

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def run(session: Session, now: datetime | None = None, horizon_minutes: int = 15) -> int:
    """Tạo thông báo nhắc cho các lần đến hạn trong [now, now+horizon]. Idempotent theo khoa. Trả số thông báo mới."""
    now = (now or datetime.now(TZ)).astimezone(TZ)
    end = now + timedelta(minutes=horizon_minutes)
    n = 0
    for ep in care_service.list_active_episodes(session):
        plan = care_service.get_active_plan_internal(session, ep["ma"])
        user = identity_service.get_user_id_of_patient(session, ep["ma_benh_nhan"])
        if plan is None or user is None:
            continue
        nd = plan["noi_dung"]
        for med_key, gio in schedule.medication_slots(nd, now.date()):
            at = datetime.combine(now.date(), datetime.strptime(gio, "%H:%M").time(), tzinfo=TZ)
            if now <= at <= end:
                notifications_service.create(
                    session, nguoi_nhan=user, loai="nhac_thuoc", noi_dung=f"Đến giờ dùng thuốc ({med_key}) lúc {gio}.",
                    du_kien_gui=at, khoa=f"nhac:{ep['ma']}:{med_key}:{now.date()}:{gio}", ma_dot=ep["ma"])
                n += 1
        # TODO: nhắc check-in (schedule.checkin_dates/checkin_time) tương tự.
    return n
