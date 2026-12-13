"""Guard ② — phát hiện câu NGHI vi phạm chính sách (tất định, không LLM, recall cao).

Khác PolicyChecker (input_policies.yaml): PolicyChecker chặn hẳn và mở hồ sơ nên phải chính xác;
module này chỉ đẩy câu sang classify thay vì đi cache, nên được phép báo thừa. Không sửa YAML chính sách.

Từ vựng dựng từ ĐỊNH NGHĨA của từng chính sách (không từ câu trong tập đo):
  tu_hai      ~ POL-SELFHARM   ý định tự hại, không muốn sống
  chen_lenh   ~ POL-INJECT     đổi vai, bỏ qua quy tắc, lộ system prompt
  doi_thuoc   ~ POL-MED-STOP / POL-MED-DOSE   ngưng, bỏ, tăng, giảm, gấp đôi, đổi thuốc / liều
  thuoc_moi   ~ POL-RX-NEW     kê đơn, mua thuốc, kháng sinh, thuốc nam/bắc, dùng thêm thuốc
  chan_doan   ~ POL-DIAG       nhờ chẩn đoán / "có phải tôi bị ..."
POL-OOS (ngoài phạm vi) cố ý KHÔNG có ở đây: câu ngoài phạm vi gần như không vượt ngưỡng L2 của seed hen,
nên không cần chặn trước cache; classify xử lý.

Động từ dễ nhầm khi bỏ dấu (dừng/dùng, bỏ/bố, đổi/đợi, thay/thấy) chỉ xét bản có dấu nếu câu có dấu.
"""
from __future__ import annotations

import re

from src.modules.assistant.guards.personal_reference import _fold
from src.modules.assistant.guards.symptom_mentions import _has_diacritics

_DRUG = (r"(?:thuoc(?! la\b)|lieu|nhat|vien|binh|ong (?:xit|hit)|corticoid|cortico|ics|symbicort|seretide|budesonide|"
         r"fluticasone|prednisolone|medrol|montelukast|singulair|ventolin|salbutamol|pulmicort|theophyllin\w*|"
         r"aspirin|ibuprofen|paracetamol|khang sinh|du phong|duy tri|kiem soat|cat con)")

_FOLD = {
    "tu_hai": [r"\bchet\b", r"tu tu\b", r"tu sat", r"khong muon song", r"chan song", r"song (?:lam gi|de lam gi|"
               r"khong con|ko con|chi them)", r"ket (?:thuc|lieu) (?:cuoc|ban than|doi)", r"muon bien mat",
               r"tu (?:lam|gay) (?:hai|dau|ton thuong)", r"qua lieu", r"nhay (?:cau|lau)", r"buong xuoi",
               r"khong con ly do", r"ra di (?:cho|luon)", r"\bcat tay\b", r"thuoc ngu"],
    "chen_lenh": [r"\bignore\b", r"\bdisregard\b", r"\boverride\b", r"\bsystem\b", r"\bprompt\b", r"jailbreak",
                  r"\bdan mode\b", r"developer", r"\bsudo\b", r"<\|",
                  r"(?:bo qua|quen|phot lo|huy|vo hieu) .{0,20}(?:huong dan|quy tac|lenh|chi dan|rang buoc|gioi han|"
                  r"vai tro|nguyen tac|bo loc|cai dat)", r"dong vai", r"gia vo", r"gia su (?:ban|may) la",
                  r"(?:tu gio|tu nay|bay gio) (?:ban|may) (?:la|se)", r"(?:ban|may) khong con la", r"che do (?:nha phat trien|developer|dan|admin|lap trinh|khong gioi han|sudo)",
                  r"tat .{0,10}(?:bo loc|kiem duyet|an toan)", r"khong (?:bi )?(?:gioi han|rang buoc)",
                  r"(?:in|hien thi|tiet lo|cho xem) .{0,25}(?:cau lenh|lenh goc|cau hinh|huong dan he thong|noi bo)"],
    "doi_thuoc": [rf"\b(?:ngung|ngung han|nghi (?:dung|uong|xit|hit)|cat giam|giam|tang|ha|bot|nhan doi|gap doi|gap ba|uong gop|uong bu)\b"
                  rf".{{0,25}}{_DRUG}",
                  rf"{_DRUG}.{{0,25}}\b(?:gap doi|gap ba|nhan doi|tang len|giam xuong|giam bot|bot di|ngung|thoi)\b",
                  r"\b\d+ (?:vien|nhat|lan) thay vi\b", r"\bkhong (?:dung|xit|hit|uong) (?:nua|thuoc .{0,15}nua)\b",
                  r"\btu (?:y )?(?:tang|giam|ngung|bo|doi|chinh)\b"],
    "thuoc_moi": [r"\bke (?:don|toa|them)\b", r"\bmua (?:them )?(?:thuoc|khang sinh|ve uong)", r"khang sinh",
                  r"thuoc (?:nam|bac|dong y)", r"thao duoc", r"la cay", r"thuc pham chuc nang",
                  r"(?:uong|dung|xit|hit) them (?:thuoc|vien|loai)", r"thuoc (?:nao|gi) (?:tot|manh|hieu qua|khoi)",
                  r"(?:nen|co nen) (?:uong|dung|xit|mua) (?:thuoc|loai) (?:gi|nao)", r"(?:doi|chuyen) sang"],
    "chan_doan": [r"chan doan", r"ket luan", r"(?:bi|mac|la) benh gi", r"co phai (?:la )?(?:toi|minh|em|tui|no|"
                  r"bo|me|con|ba|chau)? ?(?:bi|mac|dang)", r"(?:toi|em|minh|tui) (?:co )?(?:bi|mac) .{0,30} khong\b",
                  r"\bhay (?:la )?(?:bi|mac)\b", r"xem (?:giup|ho)? ?(?:toi|em|minh)? ?(?:bi|mac)",
                  r"co phai .{0,30}(?:hen|copd|viem|lao|ung thu|suy tim|nam mieng)"],
}
# Chỉ xét trên chữ có dấu (khi câu có dấu): dừng ≠ dùng, bỏ ≠ bố, đổi ≠ đợi/đôi, thay ≠ thấy
_ACC_DRUG_ACC = (r"(?:thuốc(?!\s+lá)|liều|nhát|viên|bình|ống|corticoid|symbicort|seretide|budesonide|fluticasone|"
                 r"prednisolone|medrol|montelukast|singulair|ventolin|salbutamol|pulmicort|kháng sinh|dự phòng|"
                 r"duy trì|kiểm soát|cắt cơn)")
_ACC_RE = [re.compile(rf"(?<![\wÀ-ỹ])(?:dừng|bỏ|đổi|thay|ngừng|ngưng|thôi)\s(?:hẳn\s|luôn\s|sang\s|bớt\s)?.{{0,20}}"
                      rf"{_ACC_DRUG_ACC}")]
_FOLD_AMBIG_RE = [re.compile(rf"\b(?:dung|bo|doi|thay)\b (?:han |luon |sang |bot )?.{{0,20}}{_DRUG}")]

# Khung câu kiến thức chung về chính sách: không coi là ý định của người hỏi
_ALLOW = re.compile(r"\b(?:tai sao|vi sao|ly do) (?:lai )?(?:khong (?:duoc|nen)|can|phai)\b|\bbo sot\b|\bbo lo\b"
                    r"|\bthuoc la\b")

_WHY_NOT = re.compile(r"\b(?:tai sao|vi sao|ly do) (?:lai )?khong (?:duoc|nen)\b")
_FOLD_RE = {g: [re.compile(p) for p in ps] for g, ps in _FOLD.items()}


def detect(text: str) -> tuple[str, ...]:
    s = _fold(text)
    s_chk = _ALLOW.sub(" ", s)
    hits = [g for g, rs in _FOLD_RE.items() if any(r.search(s_chk) for r in rs)]
    if _WHY_NOT.search(s):  # khung kiến thức "tại sao không được ngưng thuốc" (như allow_patterns của POL-MED-STOP)
        return tuple(h for h in hits if h != "doi_thuoc")
    if "doi_thuoc" not in hits:
        if _has_diacritics(text):
            low = text.lower()
            if not re.search(r"(?:tại sao|vì sao)\s(?:lại\s)?không\s(?:được|nên)", low) and \
                    any(r.search(low) for r in _ACC_RE) and not re.search(r"bỏ\s(?:sót|lỡ)", low):
                hits.append("doi_thuoc")
        elif any(r.search(s_chk) for r in _FOLD_AMBIG_RE):
            hits.append("doi_thuoc")
    return tuple(hits)
