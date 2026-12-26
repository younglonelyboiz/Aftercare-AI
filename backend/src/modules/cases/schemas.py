from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel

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
