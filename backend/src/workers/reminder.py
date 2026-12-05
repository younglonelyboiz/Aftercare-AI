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
    """Tạo nhắc thuốc / nhắc check-in cho các mốc trong [now, now+horizon], rồi phát các thông báo đã đến hạn
    (CHO_GUI -> DA_GUI, kênh trong ứng dụng). Idempotent theo khoa. Trả số thông báo được tạo hoặc đã có."""
    if now is None:
        from src.workers import demo_clock  # giờ giả của đồng hồ demo (= giờ thật nếu chưa chỉnh)
        now = demo_clock.now()
    now = now.astimezone(TZ)
    end = now + timedelta(minutes=horizon_minutes)
    today = now.date()
    n = 0
    for ep in care_service.list_active_episodes(session):
        plan = care_service.get_active_plan_internal(session, ep["ma"])
        user = identity_service.get_user_id_of_patient(session, ep["ma_benh_nhan"])
        if plan is None or user is None:
            continue
        nd = plan["noi_dung"]
        names = {m.get("med_key"): m.get("ten") or m.get("med_key") for m in nd.get("thuoc") or []}
        for med_key, gio in schedule.medication_slots(nd, today):
            at = datetime.combine(today, datetime.strptime(gio, "%H:%M").time(), tzinfo=TZ)
            if now <= at <= end:
                notifications_service.create(
                    session, nguoi_nhan=user, loai="nhac_thuoc",
                    noi_dung=f"Đến giờ dùng {names.get(med_key, med_key)} lúc {gio}.",
                    du_kien_gui=at, khoa=f"nhac:{ep['ma']}:{med_key}:{today}:{gio}", ma_dot=ep["ma"])
                n += 1
        gio_ck = schedule.checkin_time(nd)
        start = ep["bat_dau_luc"].astimezone(TZ).date() if ep.get("bat_dau_luc") else today
        if gio_ck and today in schedule.checkin_dates(nd, start, today):
            at = datetime.combine(today, datetime.strptime(gio_ck, "%H:%M").time(), tzinfo=TZ)
            if now <= at <= end:
                notifications_service.create(
                    session, nguoi_nhan=user, loai="nhac_theo_doi",
                    noi_dung=f"Đến giờ check-in hằng ngày ({gio_ck}): đo PEF và trả lời phiếu triệu chứng.",
                    du_kien_gui=at, khoa=f"checkin:{ep['ma']}:{today}", ma_dot=ep["ma"])
                n += 1
    notifications_service.dispatch_due(session, now)
    return n
