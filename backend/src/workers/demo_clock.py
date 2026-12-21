"""Đồng hồ demo (chỉ khi DEMO_MODE): quản trị viên đặt "giờ hệ thống giả" để trình diễn nhắc thuốc / check-in.

- Giờ giả = giờ thật + độ lệch, giữ trong bộ nhớ tiến trình (khởi động lại backend thì về giờ thật).
- Khi nhảy tới, W01 được chạy cho mọi mốc nằm giữa giờ cũ và giờ mới, nên nhắc của khoảng bỏ qua vẫn được tạo.
- Job W01 định kỳ cũng chạy theo giờ giả (`now()`), nên sau khi nhảy đồng hồ vẫn tiếp tục chạy.
- Không đổi giờ máy, không đổi ngày check-in hay mốc thời gian của dữ liệu lâm sàng.
Thông báo dùng đúng khóa chống trùng của job thật, nên không bị tạo lại khi tới giờ thật.
"""
from __future__ import annotations

import math

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.db import get_db
from src.core.errors import Forbidden, NotFound
from src.core.security import AuthContext, get_ctx
from src.modules.care import schedule
from src.modules.care import service as care_service

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_offset = timedelta(0)

router = APIRouter(tags=["demo"])


def reset_offset() -> None:
    global _offset
    _offset = timedelta(0)


def now() -> datetime:
    """Giờ hệ thống theo đồng hồ demo (giờ thật nếu chưa chỉnh)."""
    return datetime.now(TZ) + _offset


class ClockSet(BaseModel):
    at: datetime | None = None  # nhảy tới thời điểm này
    next: bool = False  # hoặc: nhảy tới mốc nhắc kế tiếp của bất kỳ bệnh nhân nào
    reset: bool = False  # hoặc: về giờ thật


class ClockOut(BaseModel):
    now: datetime
    offset_giay: int
    dang_gia: bool
    label: str | None = None
    created: int = 0


def _out(label: str | None = None, created: int = 0) -> ClockOut:
    return ClockOut(now=now(), offset_giay=int(_offset.total_seconds()), dang_gia=_offset != timedelta(0),
                    label=label, created=created)


def _next_slot(db: Session, after: datetime) -> tuple[datetime, str]:
    best: tuple[datetime, str] | None = None
    for ep in care_service.list_active_episodes(db):
        tk = [(at.astimezone(TZ), "Nhắc tái khám") for _, at in schedule.follow_up_reminders(ep.get("tai_kham_luc"))
              if at > after]
        if tk and (best is None or tk[0][0] < best[0]):
            best = tk[0]
        plan = care_service.get_active_plan_internal(db, ep["ma"])
        if plan is None:
            continue
        nd = plan["noi_dung"]
        start = ep["bat_dau_luc"].astimezone(TZ).date() if ep.get("bat_dau_luc") else after.date()
        for d in range(8):
            day = after.date() + timedelta(days=d)
            slots = [(g, "Giờ uống thuốc") for _, g in schedule.medication_slots(nd, day)]
            gio_ck = schedule.checkin_time(nd)
            if gio_ck and day in schedule.checkin_dates(nd, start, day):
                slots.append((gio_ck, "Giờ check-in"))
            cand = [(datetime.combine(day, datetime.strptime(g, "%H:%M").time(), tzinfo=TZ), lb) for g, lb in slots]
            cand = [c for c in cand if c[0] > after]
            if cand:
                c = min(cand)
                if best is None or c[0] < best[0]:
                    best = c
                break
    if best is None:
        raise NotFound("Không có lịch uống thuốc / check-in / nhắc tái khám nào sắp tới.")
    return best


def _run_between(db: Session, start: datetime, end: datetime) -> int:
    """Chạy W01 cho mọi mốc trong [start, end], tách theo ngày vì W01 xét từng ngày."""
    from src.workers import reminder  # import lười: reminder dùng now() của module này

    n, cur = 0, start
    while cur <= end:
        stop = min(end, datetime.combine(cur.date(), time(23, 59), tzinfo=TZ))
        n += reminder.run(db, now=cur, horizon_minutes=math.ceil((stop - cur).total_seconds() / 60))  # làm tròn lên: chia nguyên làm cửa sổ hụt mốc đích
        cur = datetime.combine(cur.date() + timedelta(days=1), time(0, 0), tzinfo=TZ)
    return n


@router.get("/demo/clock", response_model=ClockOut)
def get_clock(_: AuthContext = Depends(get_ctx)):
    return _out()


@router.put("/demo/clock", response_model=ClockOut)
def set_clock(body: ClockSet, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    global _offset
    if not get_settings().DEMO_MODE:
        raise Forbidden("Đồng hồ demo chỉ bật khi DEMO_MODE.")
    if ctx.role != "quan_tri_vien":
        raise Forbidden("Chỉ quản trị viên được chỉnh đồng hồ demo.")
    if body.reset:
        _offset = timedelta(0)
        return _out("Đã về giờ thật")
    cur = now()
    if body.next:
        at, label = _next_slot(db, cur)
    elif body.at is not None:
        at, label = body.at.astimezone(TZ), "Giờ đã chọn"
    else:
        raise NotFound("Cần at, next hoặc reset.")
    if at < datetime.now(TZ) - timedelta(minutes=1):
        raise Forbidden("Không lùi đồng hồ về trước giờ thật.")
    created = _run_between(db, cur, at) if at > cur else 0
    _offset = at - datetime.now(TZ)
    db.commit()
    return _out(label, created)


class ResetOut(BaseModel):
    history: dict[str, list[str | None]]
    counts: dict[str, int]


@router.post("/demo/reset", response_model=ResetOut)
def reset_demo(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Đặt lại dữ liệu demo (xem workers/demo_data.py). Đồng hồ demo về giờ thật."""
    from src.workers import demo_data
    if not get_settings().DEMO_MODE:
        raise Forbidden("Chỉ dùng khi DEMO_MODE.")
    # DEMO_MODE: mọi tài khoản demo đều được đặt lại (để bấm ngay trong lúc trình diễn).
    reset_offset()
    out = demo_data.reset(db, now())
    db.commit()
    return out
