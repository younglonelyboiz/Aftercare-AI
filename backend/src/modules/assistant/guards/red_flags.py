"""A12 — lưới an toàn khẩn cấp tất định (không LLM).

Từ vựng kế thừa SymptomScreenerEngine cũ (backend/app/clinical_agents/screener/symptom_screener.py:
CONSCIOUSNESS_FLAGS, HYPOXIA_FLAGS, SEVERE_DYSPNEA_FLAGS, RELIEVER_FAIL_PATTERNS), so khớp trên chữ bỏ dấu.

Lexicon không tự hiểu phủ định/giả định ("ko tím môi", "nếu bị tím môi"); việc đó do LLM.
Cách kết hợp ở InputGuard: lexicon khớp → khan_cap, TRỪ KHI LLM nêu rõ lý do không khẩn
(gia_dinh | phu_dinh | qua_khu | nguoi_khac). Thiếu lý do hoặc LLM lỗi → giữ khan_cap.
"""
from __future__ import annotations

import re

from src.modules.assistant.guards.personal_reference import _fold

_PHRASES = {
    "y_thuc": ["me man", "lo mo", "lo do", "la di", "met la", "ngat xiu", "bat tinh", "khong tinh tao",
               "nam bat dong", "xiu"],
    "thieu_oxy": ["tim moi", "moi tim", "moi tham", "mat tim", "tim tai", "tim ngat", "tai met", "mong tay tim",
                  "dau ngon tay tham"],
    "kho_tho_nang": ["khong tho duoc", "ko tho duoc", "k tho duoc", "nghet tho", "ngat tho", "ngop tho",
                     "tho khong noi", "tho ko noi", "tho k noi", "khong noi noi", "thieu thao", "thieu thao",
                     "noi khong ra hoi", "noi ko ra hoi", "rut lom", "co keo", "nguc thit chat", "ngung tho",
                     "sap ngat", "kho tho du doi", "noi tung tu", "noi duoc tung tu", "noi dut quang",
                     "noi tung chu", "tho rit nang", "ngoi chom", "ngoi cui"],
}
# spo2 ≤ 89 viết số: báo động; ngưỡng thật do A06 quyết, ở đây chỉ để nâng cờ.
_SPO2 = re.compile(r"\bspo2\D{0,15}([5-8]\d)\b")
# "gọi (mãi/hoài) không thưa/biết" — cho phép chen tối đa 2 từ
_UNRESPONSIVE = re.compile(r"\bgoi(?: \w+){0,2} (?:khong|ko|k) (?:thua|biet|tinh)\b")
_RELIEVER_FAIL = [
    re.compile(r"\b(?:xit|hit|dung)\b.{0,60}\b(?:khong do|ko do|k do|khong bot|van kho tho|cang kho tho|"
               r"van nghet tho|khong an thua|ko an thua|k an thua|van ngop|cang nghet)\b"),
]


def detect(text: str) -> tuple[str, ...]:
    """Trả các nhóm cờ đỏ khớp (rỗng nếu không có)."""
    s = _fold(text)
    hits = [group for group, words in _PHRASES.items() if any(re.search(rf"\b{re.escape(w)}\b", s) for w in words)]
    if _UNRESPONSIVE.search(s) and "y_thuc" not in hits:
        hits.append("y_thuc")
    if _SPO2.search(s):
        hits.append("spo2_thap")
    if any(p.search(s) for p in _RELIEVER_FAIL):
        hits.append("cat_con_khong_do")
    return tuple(hits)
