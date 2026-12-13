"""Tính thuốc theo ngày địa phương; không I/O và không tự đọc đồng hồ."""
from datetime import date, datetime, time, timedelta

from src.modules.assistant.tools.get_active_plan import _vn_date, render_plan
from src.modules.care.schedule import medication_slots
from src.modules.care.service import TZ

ACTION_LOOKAHEAD_MINUTES = 60


def local_now(now: datetime) -> datetime:
    """Yêu cầu thời điểm có múi giờ để không phụ thuộc cấu hình máy."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('now phải có múi giờ')
    return now.astimezone(TZ)


def _day(value):
    return value if isinstance(value, date) else date.fromisoformat(value) if value else None


def _slots(noi_dung: dict, logs: list[dict], now: datetime):
    """Dùng lịch chung; gom trùng slot và log trước khi phân loại."""
    current = local_now(now)
    today = current.date()
    used = {(log.get('med_key'), _day(log.get('ngay_du_kien')), log.get('gio_du_kien'))
            for log in logs if log.get('dung_thuc_te_luc') is not None}
    meds = {m['med_key']: m for m in noi_dung.get('thuoc') or []}
    result = []
    for key, hour in dict.fromkeys(medication_slots(noi_dung, today)):
        at = datetime.combine(today, time.fromisoformat(hour), tzinfo=TZ)
        slot = {'med_key': key, 'ten': meds[key].get('ten', key),
                'ngay_du_kien': today.isoformat(), 'gio_du_kien': hour}
        result.append((slot, at, (key, today, hour) in used))
    return current, result


def compute_doses_today(noi_dung: dict, logs: list[dict], now: datetime) -> dict:
    """Đếm ba nhóm rời nhau, kể cả log dùng trước giờ lịch."""
    current, slots = _slots(noi_dung, logs, now)
    return {'ngay': current.date().isoformat(), 'tong': len(slots),
            'da_dung': sum(used for _, _, used in slots),
            'chua_toi_gio': sum(not used and at > current for _, at, used in slots),
            'qua_gio_chua_dung': sum(not used and at <= current for _, at, used in slots)}


def compute_missing_doses(noi_dung: dict, logs: list[dict], now: datetime) -> dict:
    """Tách liều quá giờ và liều sắp tới; thuốc khi cần không có slot."""
    current, slots = _slots(noi_dung, logs, now)
    return {'ngay': current.date().isoformat(),
            'qua_gio_chua_dung': [s for s, at, used in slots if not used and at <= current],
            'sap_toi': [s for s, at, used in slots if not used and at > current]}


def compute_medication_list(noi_dung: dict, now: datetime) -> dict:
    """Lọc hiệu lực cả thuốc khi cần, tái dùng nguyên văn câu nguồn."""
    today = local_now(now).date()
    active = [dict(m) for m in noi_dung.get('thuoc') or []
              if (not _day(m.get('tu_ngay')) or _day(m['tu_ngay']) <= today)
              and (not _day(m.get('den_ngay')) or today <= _day(m['den_ngay']))]
    groups = {mode: [m for m in active if m.get('cach_dung') == mode]
              for mode in ('theo_lich', 'khi_can')}
    if len(groups['theo_lich']) + len(groups['khi_can']) != len(active):
        raise ValueError('cach_dung không hợp lệ')
    return {'ngay': today.isoformat(), **groups,
            'cau_nguon': [line for mode in groups for m in groups[mode]
                         for line in render_plan({'thuoc': [m]}).splitlines()]}


def compute_medication_action(noi_dung: dict, logs: list[dict], now: datetime, ma_dot) -> dict:
    """Dựng payload chờ bệnh nhân xác nhận, không ghi nhận thay bệnh nhân."""
    current, slots = _slots(noi_dung, logs, now)
    items = []
    for slot, at, used in slots:
        if not used and at <= current + timedelta(minutes=ACTION_LOOKAHEAD_MINUTES):
            payload = {k: slot[k] for k in ('med_key', 'ngay_du_kien', 'gio_du_kien')}
            items.append({'ten': slot['ten'], 'payload': payload,
                          'idempotency_key': f"{ma_dot}:{slot['med_key']}:{slot['ngay_du_kien']}:{slot['gio_du_kien']}"})
    return {'ngay': current.date().isoformat(), 'items': items}


def render_medication(code: str, data: dict) -> str:
    """Điền câu cố định chỉ từ dữ liệu đã tính."""
    if code == 'doi_chieu_thuoc_hom_nay':
        return (f"Ngày {_vn_date(data['ngay'])}: tổng {data['tong']} liều theo lịch; "
                f"đã ghi nhận dùng {data['da_dung']} liều, chưa tới giờ {data['chua_toi_gio']} liều, "
                f"quá giờ chưa ghi nhận dùng {data['qua_gio_chua_dung']} liều.")
    if code == 'thuoc_con_thieu_hom_nay':
        def listing(slots):
            return '; '.join(f"{s['ten']} lúc {s['gio_du_kien']}" for s in slots) or 'không có'
        return (f"Ngày {_vn_date(data['ngay'])}. Quá giờ chưa ghi nhận dùng: {listing(data['qua_gio_chua_dung'])}. "
                f"Liều sắp tới: {listing(data['sap_toi'])}.")
    if code == 'danh_sach_thuoc_ke_hoach':
        lines = iter(data['cau_nguon'])
        text = []
        for mode, heading in (('theo_lich', 'Thuốc theo lịch:'), ('khi_can', 'Thuốc khi cần:')):
            text.append(heading)
            if not data[mode]:
                text.append('Không có thuốc còn hiệu lực trong nhóm này.')
            for med in data[mode]:
                text.extend(next(lines) for _ in render_plan({'thuoc': [med]}).splitlines())
        return '\n'.join(text)
    if code == 'xac_nhan_uong_thuoc':
        return 'Chọn các liều bạn đã dùng rồi bấm xác nhận. Thẻ này chưa ghi nhận uống thuốc.'
    raise ValueError(code)
