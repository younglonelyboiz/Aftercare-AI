"""W01 trên Postgres thật: tạo nhắc thuốc (tên thuốc) + nhắc check-in, idempotent, phát khi đến hạn."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from src.workers import reminder

pytestmark = pytest.mark.integration
TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _plan_times(session):
    rows = session.execute(text(
        "select p.noi_dung from care_plans p join care_episodes e on e.ma = p.ma_dot "
        "where p.trang_thai='da_duyet' and e.trang_thai='dang_theo_doi'")).scalars().all()
    meds = [(m["ten"], g) for nd in rows for m in nd.get("thuoc", []) if m.get("cach_dung") == "theo_lich" for g in m.get("gio", [])]
    checkins = [nd["theo_doi"]["gio"] for nd in rows if nd.get("theo_doi")]
    return meds, checkins


def test_reminders_created_idempotent_and_dispatched(session):
    meds, checkins = _plan_times(session)
    if not meds and not checkins:
        pytest.skip("seed không có lịch")
    gio = (meds[0][1] if meds else checkins[0])
    at = datetime.combine(datetime.now(TZ).date(), datetime.strptime(gio, "%H:%M").time(), tzinfo=TZ)
    n1 = reminder.run(session, now=at - timedelta(minutes=5))
    session.commit()
    assert n1 >= 1
    count = session.scalar(text("select count(*) from notifications"))
    reminder.run(session, now=at - timedelta(minutes=5))   # chạy lại: không tạo trùng
    session.commit()
    assert session.scalar(text("select count(*) from notifications")) == count
    if meds:
        body = session.scalar(text("select noi_dung from notifications where loai='nhac_thuoc' limit 1"))
        assert meds[0][0] in body or any(name in body for name, _ in meds)
    assert session.scalar(text("select count(*) from notifications where trang_thai='DA_GUI'")) == 0
    reminder.run(session, now=at + timedelta(minutes=1))    # đã tới giờ -> phát
    session.commit()
    assert session.scalar(text("select count(*) from notifications where trang_thai='DA_GUI'")) >= 1
