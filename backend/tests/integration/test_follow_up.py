"""Lịch tái khám trên đợt + nhắc tái khám (W01) trên Postgres thật."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from src.core.errors import Forbidden
from src.modules.care import service as care_service
from src.modules.care.schemas import FollowUpIn
from src.modules.notifications import service as notifications_service
from src.workers import reminder
from tests.integration.conftest import DOCTOR_HUY, DOT_MAI, make_ctx

pytestmark = pytest.mark.integration
TZ = ZoneInfo("Asia/Ho_Chi_Minh")


@pytest.fixture
def doctor_huy():
    return make_ctx("bac_si", DOCTOR_HUY)


def _visit(days: int = 5) -> datetime:
    d = datetime.now(TZ).date() + timedelta(days=days)
    return datetime.combine(d, datetime.strptime("08:30", "%H:%M").time(), tzinfo=TZ)


def _follow_ups(session, trang_thai: str | None = None) -> list[tuple[str, str]]:
    q = "select noi_dung, trang_thai from notifications where loai='nhac_tai_kham'"
    rows = session.execute(text(q)).all()
    return [(r[0], r[1]) for r in rows if trang_thai is None or r[1] == trang_thai]


def test_set_follow_up_and_reminders(session, doctor_huy, ctx_mai):
    luc = _visit()
    ep = care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(
        tai_kham_luc=luc, noi_tai_kham="Phòng khám Hô hấp - BV Phổi", ghi_chu="Mang theo sổ theo dõi PEF"), session)
    session.commit()
    assert ep["tai_kham_luc"] == luc and ep["noi_tai_kham"] == "Phòng khám Hô hấp - BV Phổi"
    assert session.scalar(text("select count(*) from care_events where loai_su_kien='DAT_LICH_TAI_KHAM'")) == 1

    # Mốc trước 3 ngày: tạo nhắc, chạy lại không trùng, tới giờ thì phát
    at = luc - timedelta(days=3)
    reminder.run(session, now=at - timedelta(minutes=5))
    reminder.run(session, now=at - timedelta(minutes=5))
    session.commit()
    rows = _follow_ups(session)
    assert len(rows) == 1 and "còn 3 ngày" in rows[0][0] and "BV Phổi" in rows[0][0] and rows[0][1] == "CHO_GUI"
    reminder.run(session, now=at + timedelta(minutes=1))
    session.commit()
    mine = [n for n in notifications_service.list_mine(ctx_mai, session=session) if n["loai"] == "nhac_tai_kham"]
    assert len(mine) == 1 and mine[0]["trang_thai"] == "DA_GUI"

    # Mốc trước 1 ngày và 2 giờ
    reminder.run(session, now=luc - timedelta(days=1, minutes=5))
    reminder.run(session, now=luc - timedelta(hours=2, minutes=5))
    session.commit()
    assert len(_follow_ups(session)) == 3


def test_reschedule_requires_reason_and_replaces_old_reminders(session, doctor_huy):
    luc = _visit(5)
    care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(tai_kham_luc=luc), session)
    reminder.run(session, now=luc - timedelta(days=1, minutes=5))   # nhắc 1d của lịch cũ, chưa tới giờ phát
    session.commit()
    assert len(_follow_ups(session, "CHO_GUI")) == 1

    moi = _visit(10)
    with pytest.raises(care_service.Invalid):
        care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(tai_kham_luc=moi), session)
    care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(tai_kham_luc=moi, ly_do="Bệnh nhân bận"), session)
    session.commit()
    assert _follow_ups(session) == []

    reminder.run(session, now=moi - timedelta(days=1, minutes=5))
    session.commit()
    pending = _follow_ups(session, "CHO_GUI")
    assert len(pending) == 1 and moi.strftime("%d/%m/%Y") in pending[0][0]

    # Đổi về lại lịch ban đầu: nhắc của lịch đó phải sinh lại được
    care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(tai_kham_luc=luc, ly_do="Đổi lại như cũ"), session)
    reminder.run(session, now=luc - timedelta(days=1, minutes=5))
    session.commit()
    pending = _follow_ups(session, "CHO_GUI")
    assert len(pending) == 1 and luc.strftime("%d/%m/%Y") in pending[0][0]


def test_cancel_follow_up(session, doctor_huy):
    luc = _visit(5)
    care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(tai_kham_luc=luc), session)
    reminder.run(session, now=luc - timedelta(days=3, minutes=5))
    ep = care_service.cancel_follow_up(doctor_huy, DOT_MAI, "Đã khám sớm", session)
    session.commit()
    assert ep["tai_kham_luc"] is None
    assert len(_follow_ups(session, "CHO_GUI")) == 0
    reminder.run(session, now=luc - timedelta(days=1, minutes=5))   # hết lịch: không sinh nhắc mới
    session.commit()
    assert len(_follow_ups(session, "CHO_GUI")) == 0


def test_follow_up_rules(session, doctor_huy, nurse_ha):
    with pytest.raises(care_service.Invalid):   # quá khứ
        care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(tai_kham_luc=datetime.now(TZ) - timedelta(hours=1)), session)
    with pytest.raises(Forbidden):              # không phải bác sĩ phụ trách
        care_service.set_follow_up(nurse_ha, DOT_MAI, FollowUpIn(tai_kham_luc=_visit()), session)
    naive = _visit().replace(tzinfo=None)       # không kèm múi giờ -> hiểu là giờ Việt Nam
    ep = care_service.set_follow_up(doctor_huy, DOT_MAI, FollowUpIn(tai_kham_luc=naive), session)
    assert ep["tai_kham_luc"].astimezone(TZ).strftime("%H:%M") == "08:30"
