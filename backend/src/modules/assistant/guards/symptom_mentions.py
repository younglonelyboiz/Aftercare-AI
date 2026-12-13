"""Guard ② — phát hiện câu NHẮC tới triệu chứng / chỉ số / dùng thuốc cắt cơn (tất định, không LLM).

Không phân vùng, không hiểu phủ định: "hôm nay ko khò khè" vẫn là báo cáo tình trạng và phải đi
symptom_intake, nên vẫn tính là khớp. Mục tiêu là recall; câu kiến thức chung bị khớp thừa chỉ mất
cơ hội trúng cache (đi classify), không sai.

Nhóm bám theo trường của screening/rules/asthma_v1.yaml:
  kho_tho, kho_khe, ho, tuc_nguc, thuc_giac_dem, cat_con, chi_so (pef/spo2), hoat_dong, nang_len,
  + trang_thai (báo khỏe/bình thường kèm mốc thời gian), trieu_chung_khac (họng, mũi, sốt, đờm...).

So khớp trên chữ bỏ dấu. Từ ngắn dễ nhầm khi bỏ dấu (ho/họ/hồ, sốt/sót) chỉ xét bản có dấu nếu câu có dấu.
Nhóm dễ trùng câu kiến thức (cơn hen, triệu chứng khác, trạng thái) đòi thêm mốc thời gian hoặc ngôi thứ nhất.
"""
from __future__ import annotations

import re

from src.modules.assistant.guards.personal_reference import _fold

_TIME = (r"(?:hom nay|sang nay|trua nay|chieu nay|toi nay|dem nay|toi qua|dem qua|hom qua|nua dem|"
         r"may hom|may ngay|tuan nay|tuan qua|tuan roi|tuan vua|thang nay|\d+ ngay qua|\d+ ngay vua qua|"
         r"tu sang|tu trua|tu chieu|tu toi|tu hom|tu luc|nay gio|nay h|vua nay|luc nay|bay gio|bay h|bua nay|"
         r"ca ngay|ca tuan|ca dem|sang day|ngu day|thuc day|mo mat|sang ra|dao nay|gan day|\d+ tieng|\d+ phut|"
         r"hien tai|hien gio|dang)")
_SELF = r"(?:toi|tui|minh|em|tao|bo toi|me toi|ba toi|me em|bo em|con toi|con gai toi|con trai toi|nguoi nha)"

_ALWAYS = {
    "kho_tho": [r"kho tho", r"hut hoi", r"ngop", r"nghet", r"tho (?:doc|gap|nhanh|met|nang|rit|yeu|kho|hon hen|"
                r"khong|ko|k|chang|ra|binh thuong|em|de|on|deu)\b", r"hon hen", r"khong thanh cau", r"thieu hoi"],
    "kho_khe": [r"kho khe", r"khe khe", r"tho rit", r"\bkhe\b"],
    "tuc_nguc": [r"\bnguc\b"],
    "thuc_giac_dem": [r"thuc giac", r"tinh giac", r"mat ngu", r"ngu (?:khong|ko|k|chang) (?:ngon|duoc|dc|yen)",
                      r"ngu (?:ngon|yen)"],
    "chi_so": [r"\b(?:pef|spo2|sp02|luu luong dinh|oxy|nhip tim)\b\D{0,25}\d{2,3}", r"\bchua do\b",
               r"\b(?:pef|spo2)\b.{0,30}(?:giam|tang|tut|thap)"],
    "nang_len_cap": [r"tang vot", r"don dap", r"nang len nhanh", r"tro nang (?:rat )?nhanh", r"bung len"],
    "cap_cuu": [r"cap cuu", r"nhap vien", r"vao vien", r"di vien"],
    "met": [r"\bmet\b", r"\bnam bep\b", r"\bchoang\b", r"chong mat"],
}

_NEED_CONTEXT = {
    "cat_con": [r"ventolin", r"salbutamol", r"\bsaba\b", r"cat con", r"ong xanh", r"binh xanh",
                r"xit (?:lai|tiep|them|boi)"],
    "nang_len": [r"nang len", r"tro nang", r"len con", r"con hen", r"tai phat", r"dot cap"],
    "hoat_dong": [r"van dong", r"di lai", r"di bo", r"cau thang", r"lam viec", r"sinh hoat", r"viec nha",
                  r"khong lam .{0,30}(?:duoc|dc|noi)", r"\bnoi\b"],
    "trang_thai": [r"\bkhoe\b", r"binh thuong", r"\bon (?:roi|dinh|ca|han|hon)\b", r"\bvan on\b", r"\bthay on\b",
                   r"em (?:ru|han)", r"do (?:han|hon|nhieu)", r"trieu chung"],
    "trieu_chung_khac": [r"rat hong", r"dau hong", r"co hong", r"hong .{0,10}rat", r"khan tieng", r"nghet mui", r"so mui", r"chay nuoc mui",
                         r"mui .{0,15}chay", r"hat hoi", r"dau dau", r"nang dau", r"\bdom\b", r"dau rang",
                         r"mang trang", r"an (?:khong|ko|k) ngon", r"kho chiu"],
}
_COUNT = r"\b\d+ (?:nhat|lan|ngay|hom|tieng|gio)\b"

_ALWAYS_RE = {g: [re.compile(p) for p in ps] for g, ps in _ALWAYS.items()}
_CTX_RE = {g: [re.compile(p) for p in ps] for g, ps in _NEED_CONTEXT.items()}
_CONTEXT_RE = re.compile(rf"\b{_TIME}\b|\b{_SELF} (?:bi|thay|dang|van|cu|phai|da|vua|moi|hay|lai|con)\b|{_COUNT}"
                         r"|\b(?:phai|can|vua|moi|lai|van) (?:xit|hit|dung)\b|\b(?:khong|ko|k|chua) can xit\b")

# "ho" (ho khan) — chữ có dấu: chỉ "ho" trơn; chữ không dấu: loại họ tên / hồ sơ / hỗ trợ / hô hấp / giúp hộ
_HO_ACC = re.compile(r"(?<![\wÀ-ỹ])ho(?![\wÀ-ỹ])")
_HO_FOLD = re.compile(r"\bho\b(?! (?:so|ten|tro|hap|hang|va ten|chieu|khau|gia dinh))")
_HO_FOLD_PRE = re.compile(r"\b(?:giup|nho|lam|cho|ban|anh|cac|dong) ho\b")
_SOT_ACC = re.compile(r"(?<![\wÀ-ỹ])sốt(?![\wÀ-ỹ])")
_SOT_FOLD = re.compile(r"\bsot\b")
_SOT_FOLD_PRE = re.compile(r"\b(?:bo|con|thieu|quen|bi bo) sot\b")


def _has_diacritics(text: str) -> bool:
    return _fold(text) != re.sub(r"\s+", " ", re.sub(r"[^\w\s%]", " ", text.lower())).strip()


def detect(text: str) -> tuple[str, ...]:
    """Trả các nhóm triệu chứng khớp (rỗng nếu không có)."""
    s = _fold(text)
    low = text.lower()
    dia = _has_diacritics(text)
    hits = [g for g, rs in _ALWAYS_RE.items() if any(r.search(s) for r in rs)]

    if dia:
        if _HO_ACC.search(low):
            hits.append("ho")
        if _SOT_ACC.search(low):
            hits.append("trieu_chung_khac")
    else:
        if _HO_FOLD.search(s) and not _HO_FOLD_PRE.search(s):
            hits.append("ho")
        if _SOT_FOLD.search(s) and not _SOT_FOLD_PRE.search(s):
            hits.append("trieu_chung_khac")

    if _CONTEXT_RE.search(s):
        hits += [g for g, rs in _CTX_RE.items() if any(r.search(s) for r in rs)]
    return tuple(dict.fromkeys(hits))
