from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class LoginIn(BaseModel):
    ten_dang_nhap: str
    mat_khau: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: UUID
    ten_dang_nhap: str
    ten_hien_thi: str
    vai_tro: str
    quyen_bo_sung: list[str] = []


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: UUID
    ma_benh_nhan: str
    ho_ten: str
    ngay_sinh: date | None = None
    so_dien_thoai: str | None = None
