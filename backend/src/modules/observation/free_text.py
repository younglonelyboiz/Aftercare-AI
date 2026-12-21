"""Ô "Triệu chứng khác" của check-in: đọc lời kể như tin nhắn chat rồi gộp vào dữ liệu form trước khi sàng lọc.

- A12 (LLM) trích {trường: giá trị} theo FIELD_SPECS, cùng prompt với chat.
- Lưới an toàn tất định: cờ đỏ theo từ vựng (tím môi, lơ mơ, khó thở dữ dội, xịt không đỡ) được thêm cho
  những trường LLM không nhắc tới, kể cả khi LLM lỗi. Lời kể ở ô này là triệu chứng hiện tại nên chọn phía an toàn.
- Gộp chỉ làm NẶNG thêm: ô form đã có giá trị thì giữ giá trị nặng hơn; PEF/SpO2 đo trên form luôn được giữ.
Kết quả cuối do bộ sàng lọc tất định (screening) quyết, vùng Vàng/Đỏ tự mở hồ sơ cho điều dưỡng.
"""
from __future__ import annotations

from typing import Any, Callable

from src.modules.observation.schemas import FIELD_SPECS, HOAT_DONG, KHO_THO

_ORDER = {"kho_tho": KHO_THO, "hoat_dong": HOAT_DONG}
_MEASURED = ("pef", "spo2")
# nhóm cờ đỏ (assistant/guards/red_flags.detect) -> trường sàng lọc
_FLAG_FIELDS = {
    "y_thuc": ("lo_mo", True),
    "thieu_oxy": ("tim_moi", True),
    "kho_tho_nang": ("kho_tho", "kho_noi_kho_di"),
    "cat_con_khong_do": ("cat_con_khong_do", True),
}


def _default_extract(text: str, ctx) -> dict[str, Any]:
    from src.modules.assistant.factory import free_text_extractor
    return free_text_extractor().extract_symptoms(text, ctx).du_lieu


def _default_flags(text: str) -> tuple[str, ...]:
    from src.modules.assistant.guards import red_flags
    return red_flags.detect(text)


def read(text: str, ctx, extract: Callable | None = None, flags: Callable | None = None) -> dict[str, Any]:
    """Trường đọc được từ lời kể (giá trị trần). Không bao giờ raise: lỗi LLM thì còn lưới từ vựng."""
    try:
        found = dict((extract or _default_extract)(text, ctx) or {})
    except Exception:
        found = {}
    try:
        hits = (flags or _default_flags)(text)
    except Exception:
        hits = ()
    for group in hits:
        field, value = _FLAG_FIELDS.get(group, (None, None))
        if field and field not in found:
            found[field] = value
    return {k: v for k, v in found.items() if k in FIELD_SPECS}


def _worse(field: str, a: Any, b: Any) -> Any:
    if field in _ORDER:
        order = _ORDER[field]
        return b if order.index(b) > order.index(a) else a
    if FIELD_SPECS[field][0] == "bool":
        return bool(a) or bool(b)
    return max(a, b)


def merge(du_lieu: dict[str, Any], found: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Gộp `found` vào `du_lieu` (dạng Reading). Trả (dữ liệu mới, các trường đã đổi theo lời kể)."""
    out, changed = dict(du_lieu), {}
    for field, value in found.items():
        cur = du_lieu.get(field) or {}
        if cur.get("trang_thai") == "co_du_lieu":
            if field in _MEASURED:
                continue
            new = _worse(field, cur.get("gia_tri"), value)
            if new == cur.get("gia_tri"):
                continue
        else:
            new = value
        out[field] = {"trang_thai": "co_du_lieu", "gia_tri": new, "nguon": "ai_trich_xuat"}
        changed[field] = new
    return out, changed
