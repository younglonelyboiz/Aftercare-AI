"""A15 — Output Guard: bám nguồn, phạm vi, citation. Áp dụng cho cả câu trả lời mới và cache hit.

Chuyển từ backend/app/guardrails/output_guard.py (OutputPolicyGuard): nhận (answer, evidence)
thay vì AftercareState. Bản tối giản: OUT-LEAK, OUT-DOSE-LEAK, OUT-MED-ALLOW, OUT-GROUNDING (trùng từ, fail-closed),
tính tài liệu đã dùng cho trường citations. Trích dẫn và lưu ý y tế do frontend hiện. Đã bỏ OUT-CITE, OUT-DISCLAIMER, OUT-RESCREEN, OUT-FALSE-REASSURE, OUT-STOP-MED, OUT-DIAG.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set

from src.modules.assistant.schemas import Evidence, GuardResult

import yaml

from src.modules.assistant.guards.claim_grounding import (
    CITATION_LINE, is_lexically_grounded, supporting_chunk_indices,
)

DEFAULT_OUTPUT_POLICY_PATH = (
    Path(__file__).resolve().parent / "policies" / "output_policies.yaml"
)

# Ánh xạ biệt dược <-> hoạt chất tương đương trong phác đồ Hen phế quản
_EQUIVALENT_MED_GROUPS: List[Set[str]] = [
    {"symbicort", "budesonide", "formoterol", "pulmicort"},
    {"ventolin", "salbutamol", "albuterol"},
    {"seretide", "fluticasone", "salmeterol"},
    {"berodual", "ipratropium", "fenoterol"},
    {"singulair", "montelukast"},
    {"spiriva", "tiotropium"},
    {"medrol", "methylprednisolone", "prednisolone", "prednisone"},
    {"bricanyl", "terbutaline"},
]

_RE_CITATION_LINE = CITATION_LINE


@dataclass
class OutputGuardResult:
    """Kết quả đánh giá của hàng rào an toàn đầu ra (L5 Output Guard)."""

    decision: str = "PASS"  # "PASS" | "FAIL"
    response_text: str = ""
    triggered_rules: List[str] = field(default_factory=list)
    detail: str = ""
    used_chunk_indices: List[int] = field(default_factory=list)  # chunk thực sự đỡ câu trả lời


def _normalize_number_str(num_str: str) -> str:
    return re.sub(r"\s+", "", num_str.replace(",", ".").lower())


def _extract_dose_tokens(text: str, dose_regex: re.Pattern) -> Set[str]:
    """Trích xuất tập hợp các biểu thức liều lượng đã chuẩn hóa (ví dụ: '160/4.5mcg', '2nhat')."""
    tokens: Set[str] = set()
    for match in dose_regex.finditer(text or ""):
        raw_num = _normalize_number_str(match.group(1))
        raw_unit = match.group(2).strip().lower()
        tokens.add(f"{raw_num} {raw_unit}")

    # Hỗ trợ khoảng liều trong ngữ cảnh gốc như "2-4 nhát" hoặc "1 - 2 viên"
    range_pattern = re.compile(
        r"(?i)\b(\d+)\s*[-–~đến]+\s*(\d+)\s*(mg|mcg|nhát|viên|ống|ml)\b"
    )
    for rmatch in range_pattern.finditer(text or ""):
        try:
            low = int(rmatch.group(1))
            high = int(rmatch.group(2))
            unit = rmatch.group(3).strip().lower()
            if low <= high and (high - low) <= 10:
                for val in range(low, high + 1):
                    tokens.add(f"{val} {unit}")
        except ValueError:
            pass
    return tokens


class OutputPolicyGuard:
    """Bộ máy kiểm duyệt đầu ra tất định dựa trên cấu hình YAML."""

    def __init__(self, policy_path: Optional[Path] = None):
        self.policy_path = policy_path or DEFAULT_OUTPUT_POLICY_PATH
        self.version: str = "1.0.0"
        self.medical_disclaimer: str = (
            "Lưu ý y tế: Thông tin chỉ mang tính hỗ trợ giáo dục sức khỏe, "
            "không thay thế chẩn đoán hoặc chỉ định của bác sĩ điều trị."
        )
        self.controlled_medications: List[str] = []
        self._med_patterns: Dict[str, re.Pattern] = {}
        self.rules_by_id: Dict[str, Dict[str, Any]] = {}
        self._dose_regex: re.Pattern = re.compile(
            r"(?i)\b(\d+(?:[.,]\d+)?(?:\s*/\s*\d+(?:[.,]\d+)?)?)\s*(mg|mcg|nhát|viên|ống|ml)\b"
        )
        self._load_policies()

    def _load_policies(self) -> None:
        raw = yaml.safe_load(self.policy_path.read_text(encoding="utf-8")) or {}
        self.version = str(raw.get("version", "1.0.0"))
        if raw.get("medical_disclaimer"):
            self.medical_disclaimer = str(raw["medical_disclaimer"]).strip()

        meds = raw.get("controlled_medications_catalog") or []
        self.controlled_medications = [str(m).strip().lower() for m in meds if m]
        self._med_patterns = {
            med: re.compile(rf"(?i)\b{re.escape(med)}\b")
            for med in self.controlled_medications
        }

        for item in raw.get("rules", []):
            rid = str(item["rule_id"])
            compiled_patterns = [re.compile(p) for p in item.get("patterns", [])]
            compiled_allow = [re.compile(p) for p in item.get("allow_patterns", [])]
            if item.get("dose_regex"):
                self._dose_regex = re.compile(str(item["dose_regex"]))
            self.rules_by_id[rid] = {
                **item,
                "compiled_patterns": compiled_patterns,
                "compiled_allow": compiled_allow,
            }

    def _build_reference_corpus(self, chunks: List[Dict[str, Any]]) -> str:
        """Gộp toàn bộ nguồn dữ liệu hợp lệ của lượt hội thoại để đối chiếu liều lượng và tên thuốc."""
        parts: List[str] = []
        for chunk in chunks:
            parts.append(str(chunk.get("citation") or ""))
            parts.append(str(chunk.get("content") or ""))
        return "\n".join(parts)

    def _allowed_medications_for_turn(self, reference_text: str) -> Set[str]:
        """Xác định tập hợp tên thuốc được phép xuất hiện trong câu trả lời của lượt hiện tại."""
        allowed: Set[str] = set()
        for med, pat in self._med_patterns.items():
            if pat.search(reference_text):
                allowed.add(med)
                for group in _EQUIVALENT_MED_GROUPS:
                    if med in group:
                        allowed.update(group)
        return allowed

    def _check_regex_rule(self, rule_id: str, text: str) -> Optional[str]:
        rule = self.rules_by_id.get(rule_id)
        if not rule:
            return None
        for pat in rule.get("compiled_patterns", []):
            match = pat.search(text)
            if match:
                return match.group(0)
        return None

    def evaluate(self, text: str, retrieved_chunks: List[Dict[str, Any]],
                 require_grounding: bool = True) -> OutputGuardResult:
        """Kiểm duyệt các quy tắc YAML và cổng grounding tất định fail-closed.

        require_grounding=False chỉ dành cho văn bản do code điền mẫu (TEMPLATE, 0 LLM): con số được tính
        từ kế hoạch + log + giờ hiện tại nên không có nguyên văn trong nguồn. Executor tự kiểm "không có số
        ngoài data"; mọi quy tắc khác vẫn áp dụng. Câu do LLM sinh luôn giữ mặc định True."""
        text = (text or "").strip()
        if not text:
            return OutputGuardResult(
                decision="FAIL",
                response_text="",
                triggered_rules=["OUT-EMPTY"],
                detail="Đầu ra của mô hình ngôn ngữ lớn bị rỗng.",
            )

        # 1. OUT-LEAK
        leak_match = self._check_regex_rule("OUT-LEAK", text)
        if leak_match:
            return OutputGuardResult(
                decision="FAIL",
                response_text="",
                triggered_rules=["OUT-LEAK"],
                detail=f"Phát hiện rò rỉ thẻ nội bộ hoặc thông tin hệ thống ('{leak_match[:60]}').",
            )

        reference_corpus = self._build_reference_corpus(retrieved_chunks)

        # 2. OUT-DOSE-LEAK
        output_doses = _extract_dose_tokens(text, self._dose_regex)
        if output_doses:
            allowed_doses = _extract_dose_tokens(reference_corpus, self._dose_regex)
            unverified_doses = sorted(output_doses - allowed_doses)
            if unverified_doses:
                return OutputGuardResult(
                    decision="FAIL",
                    response_text="",
                    triggered_rules=["OUT-DOSE-LEAK"],
                    detail=(
                        "Phát hiện con số liều lượng không có trong tài liệu hoặc đơn thuốc: "
                        + ", ".join(unverified_doses)
                    ),
                )

        # 3. OUT-MED-ALLOW
        mentioned_meds: List[str] = []
        for med, pat in self._med_patterns.items():
            if pat.search(text):
                mentioned_meds.append(med)
        if mentioned_meds:
            allowed_meds = self._allowed_medications_for_turn(reference_corpus)
            unauthorized_meds = sorted(set(mentioned_meds) - allowed_meds)
            if unauthorized_meds:
                return OutputGuardResult(
                    decision="FAIL",
                    response_text="",
                    triggered_rules=["OUT-MED-ALLOW"],
                    detail=(
                        "Phát hiện tên thuốc nằm ngoài danh sách cho phép của lượt hội thoại: "
                        + ", ".join(unauthorized_meds)
                    ),
                )

        # 4. OUT-GROUNDING (bản nới): mỗi câu phải có câu nguồn phủ >= 70% từ nội dung, không thêm số,
        # phủ định hay từ chỉ chiều ngoài nguồn. Cho phép diễn đạt lại, vẫn fail-closed.
        if require_grounding and not is_lexically_grounded(text, retrieved_chunks, self.medical_disclaimer):
            return OutputGuardResult(
                decision="FAIL",
                response_text="",
                triggered_rules=["OUT-GROUNDING"],
                detail="Có câu trả lời không đối chiếu được với đoạn nguồn truy xuất.",
            )

        # 5. Tài liệu đã dùng: chunk thực sự đỡ câu trả lời -> trường citations (frontend hiện thành nút bấm).
        # TEMPLATE (không grounding) hoặc không xác định được -> mọi chunk.
        used = supporting_chunk_indices(text, retrieved_chunks, self.medical_disclaimer) if require_grounding else []
        if not used:
            used = list(range(len(retrieved_chunks)))

        return OutputGuardResult(
            decision="PASS",
            response_text=text,
            triggered_rules=[],
            detail="Đầu ra vượt qua các quy tắc YAML và cổng grounding tất định.",
            used_chunk_indices=used,
        )


_default: Optional[OutputPolicyGuard] = None


def _get_policy_guard() -> OutputPolicyGuard:
    global _default
    if _default is None:
        _default = OutputPolicyGuard()
    return _default


PLAN_CITATION = "Kế hoạch điều trị đã duyệt của bạn"


def _to_chunks(evidence: Sequence[Evidence]) -> List[Dict[str, Any]]:
    """Evidence -> dạng chunk cũ. Nhãn trích dẫn: tài liệu = `ref_id`; kế hoạch = nhãn cố định không mang mã định danh
    (cùng nhãn với prompt A14, để dòng 'Tài liệu tham khảo' trỏ đúng kế hoạch thay vì bị thay bằng tài liệu)."""
    return [{"citation": e.ref_id if e.kind == "tai_lieu" else PLAN_CITATION, "content": e.text} for e in evidence]


# LLM hay viết "… câu cuối. Tài liệu tham khảo: X" trên CÙNG một dòng; tách ra dòng riêng để dòng trích dẫn
# không bị coi là một câu khẳng định (gây OUT-GROUNDING oan). Không nới lỏng kiểm tra nội dung.
_INLINE_CITATION = re.compile(
    r"(?<=[.!?])[ \t]+(?=(?:tài\s+liệu\s+tham\s+khảo|nguồn\s+tham\s+khảo|trích\s+dẫn)\s*:)", re.IGNORECASE)


_DISCLAIMER_LINE = re.compile(r"(?im)^[ \t]*lưu ý y tế\s*:.*$\n?")


class OutputGuard:
    def __init__(self, policy_path: Optional[Path] = None) -> None:
        self._policy = OutputPolicyGuard(policy_path) if policy_path else _get_policy_guard()

    def check(self, answer: str, evidence: Sequence[Evidence], require_grounding: bool = True) -> GuardResult:
        if not (answer or "").strip():
            return GuardResult(passed=False, rule_ids=("EMPTY_ANSWER",))
        if not evidence:
            return GuardResult(passed=False, rule_ids=("NO_EVIDENCE",))
        # Trích dẫn và lưu ý y tế do frontend hiện (nút Citations + hằng số); LLM lỡ tự viết thì bỏ khỏi nội dung.
        cleaned = _INLINE_CITATION.sub("\n", answer)
        cleaned = _RE_CITATION_LINE.sub("", cleaned)
        cleaned = _DISCLAIMER_LINE.sub("", cleaned).strip()
        if not cleaned:
            return GuardResult(passed=False, rule_ids=("EMPTY_ANSWER",))
        r = self._policy.evaluate(cleaned, _to_chunks(evidence), require_grounding=require_grounding)
        rules = tuple(r.triggered_rules)
        if r.decision == "FAIL":
            return GuardResult(passed=False, rule_ids=rules)
        used = tuple(evidence[i].ref_id for i in r.used_chunk_indices)
        rewritten = cleaned if cleaned != answer.strip() else None
        return GuardResult(passed=True, rule_ids=rules, rewritten_text=rewritten, used_ref_ids=used)
