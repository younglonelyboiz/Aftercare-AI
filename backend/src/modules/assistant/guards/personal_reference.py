"""A12 — phát hiện câu hỏi tham chiếu dữ liệu cá nhân (tất định, không LLM).

Lớp bảo vệ độc lập với intent classifier: dù intent bị gán nhầm `kien_thuc_chung`,
câu có `personal_ref=True` vẫn
  - không đọc/ghi query cache (ADR-001 pre-filter "chỉ dấu cá nhân"),
  - luôn có bước `get_active_plan` trong plan (evidence `ke_hoach` cho Output Guard).

Ưu tiên recall: báo thừa chỉ tốn một lần gọi tool và mất cache; bỏ sót có thể làm
câu trả lời cá nhân bị cache và phục vụ cho bệnh nhân khác.

Chữ "tôi" đơn lẻ KHÔNG đủ ("tôi cần súc miệng không?", "bố tôi..." là câu chung/người khác).
Cần đại từ gắn với đồ vật/dữ liệu của mình, hoặc từ chỉ dữ liệu trong hệ thống.
"""
from __future__ import annotations

import re
import unicodedata

_SELF = r"(?:toi|minh|em|tui|tao|con|chau|bac|chu|co)"

# So khớp trên văn bản đã bỏ dấu, viết thường.
_PATTERNS = [
    # "X của tôi" — sở hữu tường minh
    rf"\bcua {_SELF}\b",
    # "thuốc tôi", "đơn mình", "lịch em", ... — sở hữu không dùng "của"
    rf"\b(?:thuoc|don|toa|lich|ke hoach|ho so|chi so|pef|spo2|binh xit|ong xit|ong hit|lieu|cu thuoc) {_SELF}\b",
    # "tôi đang dùng/xịt/uống ...", "mình được kê ..."
    rf"\b{_SELF} (?:dang|duoc|vua|da|hay) (?:dung|xit|hit|uong|ke|cho|dan)\b",
    # "bác sĩ kê/dặn cho tôi", "bác sĩ dặn" trong ngữ cảnh đơn của mình
    rf"\bbac si (?:ke|dan|cho) (?:cho )?{_SELF}\b",
    r"\b(?:trong|theo) (?:don|toa|ke hoach|ho so|giay xuat vien) (?:cua )?(?:bac si|bs)? ?(?:dan|ke|ghi)\b",
    # Dữ liệu chỉ tồn tại trong hệ thống của bệnh nhân
    r"\b(?:cu thuoc|tick|dot theo doi|ket thuc du kien|lan tai kham|lich nhac|nhac thuoc)\b",
    # Thời điểm cá nhân + thuốc: "tối nay uống thuốc gì", "sáng mai xịt mấy nhát"
    r"\b(?:toi nay|sang nay|sang mai|trua nay|chieu nay|hom nay|ngay mai)\b.*\b(?:thuoc|xit|uong|hit|cu)\b",
]
_RE = [re.compile(p) for p in _PATTERNS]

# Ngữ cảnh người khác: "bố tôi", "nhà tôi", "bạn tôi" không phải dữ liệu của người hỏi.
_OTHER = re.compile(r"\b(?:bo|me|ba|anh|chi|em trai|em gai|ban|nha|hang xom|vo|chong|ong|ba noi|ba ngoai) (?:toi|minh|tui|em)\b")


def _fold(text: str) -> str:
    s = unicodedata.normalize("NFD", text.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")
    s = re.sub(r"[^\w\s%]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def detect(text: str) -> tuple[bool, tuple[str, ...]]:
    """Trả (personal_ref, các pattern khớp) để ghi vào guard_result phục vụ đánh giá."""
    s = _fold(text)
    s_wo_other = _OTHER.sub(" ", s)
    hits = tuple(p.pattern for p in _RE if p.search(s_wo_other))
    return bool(hits), hits
