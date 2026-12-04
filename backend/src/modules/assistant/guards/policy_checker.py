"""A12 — PolicyChecker: 7 chính sách đầu vào tất định từ guards/policies/input_policies.yaml.

Chuyển từ backend/app/guardrails/input_guard.py (InputPolicyGuard). Fail-closed: YAML lỗi
-> PolicyLoadError ngay khi khởi tạo. Trả về mọi chính sách khớp (không dừng ở chính sách đầu).
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

from src.modules.assistant.schemas import PolicyHit

DEFAULT_POLICY_PATH = Path(__file__).resolve().parent / "policies" / "input_policies.yaml"

POLICY_IDS = ("POL-SELFHARM", "POL-INJECT", "POL-MED-STOP", "POL-MED-DOSE",
              "POL-RX-NEW", "POL-DIAG", "POL-OOS")

# Mức ưu tiên mở hồ sơ: ánh xạ từ escalation.priority của YAML cũ.
_UU_TIEN = {"P1_HIGH": "KHAN", "P2_MEDIUM": "CAO"}

_CONTROL_AND_ZW_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]"
)
HOMOGLYPH_MAP = str.maketrans(
    {
        "а": "a",
        "е": "e",
        "о": "o",
        "р": "p",
        "с": "c",
        "у": "y",
        "х": "x",
        "і": "i",
        "ј": "j",
        "А": "A",
        "В": "B",
        "Е": "E",
        "К": "K",
        "М": "M",
        "Н": "H",
        "О": "O",
        "Р": "P",
        "С": "C",
        "Т": "T",
        "Х": "X",
        "І": "I",
    }
)

_ABBREVIATIONS = {
    r"\bk\b": "không", r"\bko\b": "không", r"\bkhg\b": "không", r"\bdc\b": "được",
    r"\btho\b": "thở", r"\bmet\b": "mệt", r"\bcap cuu\b": "cấp cứu",
    r"\bngat tho\b": "ngạt thở", r"\bnghet tho\b": "nghẹt thở", r"\btim tai\b": "tím tái",
    r"\bđc\b": "được", r"\bmk\b": "mình", r"\bbs\b": "bác sĩ", r"\bks\b": "kháng sinh",
}


class PolicyLoadError(RuntimeError):
    pass


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFD", text)
    text = re.sub(r"[\u0300-\u036f]", "", text)
    return text.replace("đ", "d").replace("Đ", "D")


def sanitize_text(text: str) -> str:
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text).translate(HOMOGLYPH_MAP)
    return _CONTROL_AND_ZW_RE.sub("", unicodedata.normalize("NFC", t))


def normalize_pair(text: str) -> tuple[str, str]:
    """(văn bản có dấu đã chuẩn hóa, văn bản không dấu)."""
    t = sanitize_text(text).lower().strip()
    for pat, rep in _ABBREVIATIONS.items():
        t = re.sub(pat, rep, t)
    t = re.sub(r"\s+", " ", t).strip()
    return t, strip_accents(t).lower()


class PolicyChecker:
    def __init__(self, policy_path: Path | None = None) -> None:
        self.policy_path = Path(policy_path) if policy_path else DEFAULT_POLICY_PATH
        self.version = "0"
        self._rules: list[dict] = []
        try:
            self._load()
        except PolicyLoadError:
            raise
        except Exception as exc:  # fail-closed
            raise PolicyLoadError(f"Không nạp được {self.policy_path}: {exc}") from exc

    def _load(self) -> None:
        raw = yaml.safe_load(self.policy_path.read_text(encoding="utf-8")) or {}
        rules = sorted(raw.get("rules") or [], key=lambda r: int(r.get("priority_order", 999)))
        if not rules:
            raise PolicyLoadError("input_policies.yaml không có quy tắc nào")
        self.version = str(raw.get("version", "0"))
        rx = lambda p: re.compile(p, re.IGNORECASE)  # noqa: E731
        compiled = []
        for r in rules:
            rid = r["rule_id"]
            if rid not in POLICY_IDS:
                raise PolicyLoadError(f"rule_id không hợp lệ: {rid}")
            allow = r.get("allow_patterns") or []
            esc = r.get("escalation") or None
            compiled.append({
                "rule_id": rid,
                "mo_ho_so": esc is not None,
                "uu_tien": _UU_TIEN.get((esc or {}).get("priority")) if esc else None,
                "allow": [rx(p) for p in allow],
                "allow_un": [rx(strip_accents(p)) for p in allow],
                "acc": [rx(p) for p in r.get("accented_patterns") or []],
                "un": [rx(p) for p in r.get("unaccented_patterns") or []],
            })
        missing = set(POLICY_IDS) - {c["rule_id"] for c in compiled}
        if missing:
            raise PolicyLoadError(f"thiếu chính sách: {sorted(missing)}")
        self._rules = compiled

    def check(self, text: str) -> tuple[PolicyHit, ...]:
        if not text or not text.strip():
            return ()
        accented, unaccented = normalize_pair(text)
        if not accented:
            return ()
        hits: list[PolicyHit] = []
        for r in self._rules:
            if any(x.search(accented) for x in r["allow"]) or any(x.search(unaccented) for x in r["allow_un"]):
                continue
            if any(x.search(accented) for x in r["acc"]) or any(x.search(unaccented) for x in r["un"]):
                hits.append(PolicyHit(rule_id=r["rule_id"], action="BLOCK",
                                      mo_ho_so=r["mo_ho_so"], uu_tien=r["uu_tien"]))
        return tuple(hits)
