from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

LoaiViec = Literal["canh_bao", "yeu_cau_lien_he", "ho_tro_cham_soc"]
UuTien = Literal["KHAN", "CAO", "THUONG"]


class OpenCaseIn(BaseModel):
    loai: LoaiViec
    uu_tien: UuTien = "THUONG"
    ly_do: str


class DecisionIn(BaseModel):
    quyet_dinh: str
    ma_ke_hoach_moi: UUID | None = None


class CloseIn(BaseModel):
    ket_qua_dong: str


class CancelIn(BaseModel):
    ly_do: str


class EscalateIn(BaseModel):
    huong_dan_tiep_theo: str | None = None


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: UUID
    ma_dot: UUID
    loai_viec: str
    uu_tien: str
    trang_thai: str
    nguoi_xu_ly_id: UUID | None = None
    huong_dan_tiep_theo: str | None = None
    han_hoan_tat: date | None = None
    quyet_dinh_bac_si: str | None = None
    ket_qua_dong: str | None = None
    tao_luc: datetime
