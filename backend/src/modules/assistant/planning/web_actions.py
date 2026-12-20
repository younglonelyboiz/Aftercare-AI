"""Thao tác web qua chat (kiểu trợ lý giọng nói): agent chỉ ĐỀ XUẤT, code kiểm tra và dựng thẻ.

Agent gọi công cụ ảo `thao_tac_web` với {"loai": ..., ...}. Không có lời gọi API nào ở đây:
- mo_trang: mở một tab của cổng bệnh nhân (frontend tự mở, vô hại).
- dien_checkin: mở form check-in và điền sẵn số đo / triệu chứng bệnh nhân vừa nói; bệnh nhân tự bấm Gửi.
- xac_nhan_uong_thuoc: thẻ các liều hôm nay chưa ghi; danh sách liều do code tính từ kế hoạch
  (executor xac_nhan_uong_thuoc), LLM không nêu được liều; bệnh nhân bấm mới gọi API.
Câu trả lời đi kèm do code viết sẵn, không qua LLM.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

TOOL_NAME = "thao_tac_web"

TABS = {"overview": "Tổng quan", "checkin": "Check-in", "plan": "Kế hoạch điều trị", "history": "Lịch sử"}
# Triệu chứng điền sẵn được (khớp state symptoms của PatientCheckinForm). Khó thở nặng không có ở đây:
# câu đó đi nhánh khẩn cấp (cờ đỏ) trước khi tới agent.
SYMPTOMS = {"thuc_giac_dem": "nightWaking", "dung_thuoc_cat_con": "relieverUsed", "han_che_van_dong": "activityLimited"}
SYMPTOM_LABELS = {"thuc_giac_dem": "thức giấc ban đêm", "dung_thuoc_cat_con": "phải dùng thuốc cắt cơn",
                  "han_che_van_dong": "hạn chế vận động"}

SPEC = (
    f'- {TOOL_NAME}: thao tác trên web giúp bệnh nhân (không ghi dữ liệu). args là MỘT trong:\n'
    '  {"loai": "mo_trang", "tab": "overview|checkin|plan|history"}  (tổng quan | check-in | kế hoạch điều trị | lịch sử)\n'
    '  {"loai": "dien_checkin", "pef": số L/phút?, "spo2": số %?, "trieu_chung": ["thuc_giac_dem"|"dung_thuoc_cat_con"|"han_che_van_dong"]?}\n'
    '  {"loai": "xac_nhan_uong_thuoc"}  (thẻ xác nhận các liều hôm nay; hệ thống tự tính liều)'
)


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MoTrang(_Base):
    loai: Literal["mo_trang"]
    tab: Literal["overview", "checkin", "plan", "history"]


class DienCheckin(_Base):
    loai: Literal["dien_checkin"]
    pef: int | None = Field(None, ge=50, le=900)
    spo2: int | None = Field(None, ge=70, le=100)
    trieu_chung: list[Literal["thuc_giac_dem", "dung_thuoc_cat_con", "han_che_van_dong"]] = []


class XacNhanUongThuoc(_Base):
    loai: Literal["xac_nhan_uong_thuoc"]


_MODELS = {"mo_trang": MoTrang, "dien_checkin": DienCheckin, "xac_nhan_uong_thuoc": XacNhanUongThuoc}


def validate(args: dict) -> tuple[BaseModel | None, str]:
    """args của agent -> model hợp lệ, hoặc (None, lý do) để agent sửa."""
    model = _MODELS.get(str((args or {}).get("loai")))
    if model is None:
        return None, f"loai phải là một trong: {', '.join(_MODELS)}."
    try:
        return model.model_validate(args), ""
    except ValidationError as e:
        err = e.errors()[0]
        return None, f"{'.'.join(map(str, err.get('loc', ())))}: {err.get('msg', '')}"


def navigate_card(tab: str) -> tuple[str, dict]:
    label = TABS[tab]
    return (f"Mình đã mở trang {label} cho bạn.",
            {"type": "navigate", "code": f"navigate:{tab}", "tab": tab, "label": f"Mở {label}", "auto": True})


def checkin_card(a: DienCheckin) -> tuple[str, dict]:
    if a.pef is None and a.spo2 is None and not a.trieu_chung:
        text = "Mình đã mở form check-in. Bạn điền chỉ số rồi bấm Gửi nhé."
    else:
        parts = ([f"PEF {a.pef} L/phút"] if a.pef is not None else []) + \
                ([f"SpO2 {a.spo2}%"] if a.spo2 is not None else []) + [SYMPTOM_LABELS[s] for s in a.trieu_chung]
        text = "Mình đã mở form check-in và điền sẵn: " + ", ".join(parts) + ". Bạn kiểm tra lại rồi bấm Gửi nhé."
    prefill = {k: v for k, v in (("pef", a.pef), ("spo2", a.spo2)) if v is not None}
    if a.trieu_chung:
        prefill["symptoms"] = {SYMPTOMS[s]: True for s in a.trieu_chung}
    return text, {"type": "dien_checkin", "tab": "checkin", "prefill": prefill, "label": "Mở form check-in",
                  "auto": True}
