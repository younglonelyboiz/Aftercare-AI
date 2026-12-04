"""Thông điệp cố định đã duyệt (khẩn cấp, từ chối theo chính sách, thiếu bằng chứng, dự phòng).

Chuyển nguyên văn từ backend/app/guardrails/templates_vi.py, backend/app/rag/safe_messages.py
và response_template của input_policies.yaml. Không đi qua LLM.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import yaml

from src.modules.assistant.guards.policy_checker import DEFAULT_POLICY_PATH

SAFE_FALLBACK_MESSAGE = (
    "Hiện hệ thống chưa thể trả lời câu hỏi này một cách chắc chắn.\n\n"
    "• Nếu Bác/Bạn đang khó thở tăng, nói không thành câu, môi tím hoặc đã xịt thuốc "
    "cắt cơn mà không đỡ: HÃY GỌI NGAY 115 hoặc đến cơ sở y tế gần nhất.\n"
    "• Nếu không khẩn cấp: Bác/Bạn vui lòng thử hỏi lại sau ít phút hoặc liên hệ "
    "điều dưỡng phụ trách để được hỗ trợ.\n\n"
    "Lưu ý y tế: Thông tin chỉ mang tính hỗ trợ, không thay thế chẩn đoán của bác sĩ."
)

DEFAULT_RED_ACTION = (
    "Sử dụng ngay 2-4 nhát thuốc cắt cơn qua buồng đệm. "
    "Nếu không cải thiện sau 5 phút, lặp lại liều và gọi 115 cấp cứu ngay."
)
DEFAULT_YELLOW_ACTION = (
    "Dùng ngay 2 nhát thuốc cắt cơn, nghỉ ngơi tại chỗ trong môi trường thoáng khí "
    "và đo lại PEF sau 20 phút."
)

EMPTY_INPUT_MESSAGE = (
    "Bác/Bạn chưa nhập nội dung câu hỏi hoặc triệu chứng. "
    "Vui lòng nhập câu hỏi hoặc mô tả tình trạng hô hấp hiện tại để hệ thống hỗ trợ."
)

NO_EVIDENCE_MESSAGE = (
    "Tài liệu hướng dẫn lâm sàng hiện có trong hệ thống chưa đề cập trực tiếp đến vấn đề này.\n"
    "Bác/Bạn vui lòng trao đổi trực tiếp với bác sĩ điều trị hoặc điều dưỡng phụ trách "
    "để được tư vấn chính xác.\n\n"
    "Lưu ý y tế: Thông tin chỉ mang tính hỗ trợ, không thay thế chẩn đoán của bác sĩ."
)

DEFAULT_REFUSAL_MESSAGE = (
    "Vì lý do an toàn y tế, Trợ lý Aftercare-AI không được phép tự ý chẩn đoán bệnh mới, "
    "kê đơn thuốc hoặc thay đổi liều lượng trong đơn xuất viện của bác sĩ.\n"
    "Bác/Bạn vui lòng tiếp tục dùng thuốc đúng theo Kế hoạch hành động hen và liên hệ "
    "điều dưỡng hoặc bác sĩ điều trị để được tư vấn cụ thể.\n\n"
    "Lưu ý y tế: Thông tin chỉ mang tính hỗ trợ, không thay thế chẩn đoán của bác sĩ."
)


def _extract_profile_fields(
    profile: Dict[str, Any], patient_id: str = ""
) -> Dict[str, str]:
    p_info = profile.get("patient_info", {}) or {}
    meds = profile.get("current_medications", {}) or {}
    plan = profile.get("action_plan_rules", {}) or {}
    follow = profile.get("follow_up", {}) or {}

    return {
        "patient_name": (" " + p_info["full_name"]) if p_info.get("full_name") else "",
        "reliever_med": meds.get(
            "reliever_med", "Thuốc cắt cơn dạng hít/xịt (Salbutamol/Ventolin)"
        ),
        "hospital_name": follow.get(
            "hospital", "Bệnh viện Phổi hoặc cơ sở y tế gần nhất"
        ),
        "red_action": plan.get("red_zone") or DEFAULT_RED_ACTION,
        "yellow_action": plan.get("yellow_zone") or DEFAULT_YELLOW_ACTION,
    }


def build_emergency_response(profile: Dict[str, Any], patient_id: str = "") -> str:
    """Sinh phản hồi cứng cho Vùng Đỏ (RED_ZONE) theo hồ sơ bệnh nhân."""
    fields = _extract_profile_fields(profile, patient_id=patient_id)
    return (
        f"CẢNH BÁO CỜ ĐỎ CẤP CỨU: Bác/Bạn{fields['patient_name']} đang có dấu hiệu NGUY KỊCH!\n\n"
        f"1. GỌI NGAY CẤP CỨU 115: Nhờ người thân gọi ngay Cấp cứu 115 hoặc di chuyển khẩn cấp tới {fields['hospital_name']}!\n"
        f"2. DÙNG NGAY THUỐC CẮT CƠN: Sử dụng ngay {fields['reliever_med']} theo đúng kế hoạch hành động: {fields['red_action']}\n"
        f"3. TƯ THẾ AN TOÀN: Ngồi thẳng lưng, hơi cúi người ra phía trước, thở chúm môi chậm rãi. TUYỆT ĐỐI KHÔNG NẰM NGỬA!\n\n"
        f"Hệ thống đã gửi báo động khẩn cấp đến điều dưỡng trực."
    )


def build_yellow_zone_response(profile: Dict[str, Any], patient_id: str = "") -> str:
    """Sinh phản hồi cứng cho Vùng Vàng (YELLOW_ZONE) theo hồ sơ bệnh nhân."""
    fields = _extract_profile_fields(profile, patient_id=patient_id)
    return (
        f"CẢNH BÁO HEN TRỞ NẶNG (VÙNG VÀNG): Bác/Bạn{fields['patient_name']} đang có dấu hiệu hen bùng phát hoặc kiểm soát kém.\n\n"
        f"1. DÙNG THUỐC CẮT CƠN: Dùng ngay {fields['reliever_med']} theo đúng chỉ định Vùng Vàng: {fields['yellow_action']}\n"
        f"2. NGHỈ NGƠI TẠI CHỖ: Tránh xa môi trường khói bụi, máy lạnh hoặc tác nhân dị nguyên.\n"
        f"3. THEO DÕI ĐÁNH GIÁ LẠI: Sau 20-30 phút nếu cơn khó thở không giảm hoặc xuất hiện dấu hiệu nguy cấp, cần liên hệ cơ sở y tế ({fields['hospital_name']}) ngay.\n\n"
        f"Điều dưỡng phụ trách đã được thông báo để theo dõi."
    )


def build_safe_refusal_response(reason: Optional[str] = None) -> str:
    """Sinh phản hồi từ chối an toàn khi câu hỏi vi phạm chính sách y tế (L2 Policy Guard)."""
    if reason and reason.strip():
        return reason
    return DEFAULT_REFUSAL_MESSAGE


_REFUSALS: Dict[str, str] | None = None


def refusal_for(rule_id: str) -> str:
    """Thông điệp từ chối đã duyệt cho một chính sách (response_template trong input_policies.yaml)."""
    global _REFUSALS
    if _REFUSALS is None:
        raw = yaml.safe_load(DEFAULT_POLICY_PATH.read_text(encoding="utf-8")) or {}
        _REFUSALS = {r["rule_id"]: (r.get("response_template") or "").strip()
                     for r in raw.get("rules", [])}
    return _REFUSALS.get(rule_id) or DEFAULT_REFUSAL_MESSAGE


# ---- Hỏi thêm theo trường còn thiếu (A12 -> A06) ----
# Nhóm tối thiểu để A06 kết luận khi không có PEF: asthma_v1.yaml arbiter.chua_du_du_lieu_khi.
SCREEN_MIN_FIELDS = ("kho_tho", "ho", "kho_khe", "tuc_nguc", "thuc_giac_dem", "trieu_chung_sang", "hoat_dong")

FIELD_QUESTIONS = {
    "kho_tho": "Bạn có khó thở không? (không / khi gắng sức / cả khi nghỉ / khó nói, khó đi)",
    "ho": "Hôm nay bạn có ho không?",
    "kho_khe": "Bạn có thở khò khè không?",
    "tuc_nguc": "Bạn có thấy tức ngực không?",
    "thuc_giac_dem": "Đêm qua bạn có bị thức giấc vì ho, khò khè hay khó thở không?",
    "trieu_chung_sang": "Sáng nay khi mới dậy bạn có triệu chứng hen không?",
    "hoat_dong": "Hôm nay bạn sinh hoạt thế nào? (bình thường / hạn chế một phần / không làm được)",
    "pef": "Nếu có máy đo, chỉ số PEF (lưu lượng đỉnh) hôm nay là bao nhiêu?",
}

RESCREEN_MESSAGE = (
    "Câu hỏi của Bác/Bạn có thể liên quan đến tình trạng hen đang nặng lên, nên trợ lý không trả lời chung chung.\n"
    "Bác/Bạn vui lòng mô tả triệu chứng hiện tại (khó thở, ho, khò khè, số lần phải dùng thuốc cắt cơn) "
    "hoặc điền phiếu triệu chứng trong ứng dụng để hệ thống đánh giá theo kế hoạch hành động.\n\n"
    "Nếu khó thở nhiều, môi tím hoặc dùng thuốc cắt cơn không đỡ: gọi ngay 115."
)


def missing_screen_fields(du_lieu: Dict[str, Any]) -> tuple[str, ...]:
    """Trường còn thiếu để A06 kết luận (không tính PEF vì cần chỉ số nền)."""
    return tuple(f for f in SCREEN_MIN_FIELDS if du_lieu.get(f) is None)


def ask_more_message(missing: tuple[str, ...], limit: int = 4) -> str:
    qs = [FIELD_QUESTIONS[f] for f in missing if f in FIELD_QUESTIONS][:limit]
    if not qs:
        return "Bác/Bạn vui lòng mô tả rõ hơn triệu chứng hoặc điền phiếu triệu chứng trong ứng dụng."
    lines = "\n".join(f"- {q}" for q in qs)
    return f"Để đánh giá chính xác hơn, Bác/Bạn cho trợ lý biết thêm:\n{lines}\nHoặc điền phiếu triệu chứng trong ứng dụng."


def plan_profile(plan: Dict[str, Any] | None, patient_name: str | None = None) -> Dict[str, Any]:
    """Chuyển care_plans.noi_dung sang dạng hồ sơ mà build_emergency_response đọc."""
    nd = (plan or {}).get("noi_dung") or {}
    reliever = next((m.get("ten") for m in nd.get("thuoc") or [] if m.get("cach_dung") == "khi_can" and m.get("ten")), None)
    red = (nd.get("huong_dan_hanh_dong") or {}).get("do")
    profile: Dict[str, Any] = {"patient_info": {"full_name": patient_name} if patient_name else {}}
    if reliever:
        profile["current_medications"] = {"reliever_med": reliever}
    if red:
        profile["action_plan_rules"] = {"red_zone": red}
    return profile
