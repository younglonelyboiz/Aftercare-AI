"""Tính lịch nhắc thuốc / check-in từ `noi_dung` (dùng chung W01, W02). Hàm thuần."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Mapping


def _d(v: Any) -> date | None:
    if v is None or isinstance(v, date):
        return v
    return date.fromisoformat(str(v))


def medication_slots(noi_dung: Mapping[str, Any], ngay: date) -> list[tuple[str, str]]:
    """[(med_key, 'HH:MM')] các lần dùng thuốc theo lịch trong ngày `ngay`. Thuốc khi_can không có lịch (BR-07)."""
    out: list[tuple[str, str]] = []
    for med in noi_dung.get("thuoc") or []:
        if med.get("cach_dung") != "theo_lich":
            continue
        tu, den = _d(med.get("tu_ngay")), _d(med.get("den_ngay"))
        if (tu and ngay < tu) or (den and ngay > den):
            continue
        out.extend((med["med_key"], g) for g in med.get("gio") or [])
    return sorted(out, key=lambda x: (x[1], x[0]))


def checkin_dates(noi_dung: Mapping[str, Any], start: date, end: date) -> list[date]:
    """Các ngày có check-in theo lịch trong [start, end], bước `moi_n_ngay` tính từ `start`. Rỗng nếu kế hoạch không có theo_doi."""
    td = noi_dung.get("theo_doi")
    if not td or end < start:
        return []
    step = max(int(td.get("moi_n_ngay", 1)), 1)
    return [start + timedelta(days=i) for i in range(0, (end - start).days + 1, step)]


def checkin_time(noi_dung: Mapping[str, Any]) -> str | None:
    td = noi_dung.get("theo_doi")
    return td.get("gio") if td else None


# Mốc nhắc tái khám: (nhãn trong khóa chống trùng, khoảng trước giờ khám)
FOLLOW_UP_OFFSETS: tuple[tuple[str, timedelta], ...] = (
    ("3d", timedelta(days=3)),
    ("1d", timedelta(days=1)),
    ("2h", timedelta(hours=2)),
)


def follow_up_reminders(tai_kham_luc: datetime | None) -> list[tuple[str, datetime]]:
    """[(nhãn, thời điểm nhắc)] cho lịch tái khám, theo thứ tự thời gian. Rỗng nếu chưa có lịch."""
    if tai_kham_luc is None:
        return []
    return sorted(((nhan, tai_kham_luc - d) for nhan, d in FOLLOW_UP_OFFSETS), key=lambda x: x[1])
