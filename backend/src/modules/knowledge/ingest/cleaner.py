"""Làm sạch văn bản tiếng Việt bóc từ PDF: chỉ các luật tổng quát, không vá riêng từng tài liệu.

Lấy từ phần chung của script Docling cũ (scripts/convert_all_with_docling_nlp.py); các bản vá chỉ đúng
cho BYT 1851 / GINA 2023 / Bến Lức đã bỏ vì không áp được cho PDF mới.
"""
from __future__ import annotations

import re
import unicodedata

# Font cũ (TCVN3 / VNI nhúng lỗi) và ký hiệu Symbol bị map vào vùng Private Use.
_CHAR_FIXES = {
    "Ƣ": "Ư", "ƣ": "ư",
    "": "β", "": "≥", "": "≤", "": "±", "": "°",
    "­": "",  # soft hyphen
}

_VOWEL_LO = "áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ"
_VOWEL_UP = _VOWEL_LO.upper()
# "thuố c", "bệ nh": nguyên âm có dấu + khoảng trắng + phụ âm cuối hợp lệ của tiếng Việt.
_INTRA_LO = re.compile(rf"([{_VOWEL_LO}])\s+(ng|nh|ch|c|m|n|p|t)\b")
_INTRA_UP = re.compile(rf"([{_VOWEL_UP}])\s+(NG|NH|CH|C|M|N|P|T)\b")
# "ngườ i", "mớ i": vần ơi bị tách (từ đơn "ờ"/"ớ" đứng trước "i" gần như không có).
_OI_SPLIT = re.compile(r"([ờớởỡợỜỚỞỠỢ])\s+([iI])\b")
_DANGLING_MARK = re.compile(r"([A-Za-zÀ-ỹ])\s*[\n\r]*\s*([̀-ͯ])")


def clean_vietnamese_text(text: str) -> str:
    if not text:
        return ""
    for old, new in _CHAR_FIXES.items():
        text = text.replace(old, new)
    text = _DANGLING_MARK.sub(r"\1\2", text)          # dấu thanh tổ hợp bị rớt dòng / trôi sau khoảng trắng
    text = unicodedata.normalize("NFC", text)
    for _ in range(2):
        text = _INTRA_LO.sub(r"\1\2", text)
        text = _INTRA_UP.sub(r"\1\2", text)
    text = _OI_SPLIT.sub(r"\1\2", text)
    text = re.sub(r"^\s*#\s*$", "", text, flags=re.MULTILINE)        # dấu # mồ côi
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()
