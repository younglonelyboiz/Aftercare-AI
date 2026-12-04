from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    ten_dang_nhap: str = Field(validation_alias=AliasChoices("ten_dang_nhap", "username"))
    mat_khau: str = Field(validation_alias=AliasChoices("mat_khau", "password"))


class MeOut(BaseModel):
    """Người dùng hiện tại + ngữ cảnh phiên (đợt đang mở lấy từ DB)."""
    ma: UUID
    ten_dang_nhap: str
    ten_hien_thi: str
    vai_tro: str
    quyen_bo_sung: list[str] = []
    patient_id: UUID | None = None
    ma_dot: UUID | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: MeOut | None = None


class DemoLoginIn(BaseModel):
    ma: UUID = Field(validation_alias=AliasChoices("ma", "user_id"))


class DemoAccount(BaseModel):
    ma: UUID
    ten_dang_nhap: str
    ten_hien_thi: str
    vai_tro: str
    patient_id: UUID | None = None


class DemoAccountsOut(BaseModel):
    enabled: bool
    accounts: list[DemoAccount] = []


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
    ma_dot_dang_mo: UUID | None = None  # đợt đang mở (nếu có), để frontend thao tác theo đợt


class AdminUserOut(BaseModel):
    ma: UUID
    ten_dang_nhap: str
    ten_hien_thi: str
    vai_tro: str
    quyen_bo_sung: list[str] = []
    dang_hoat_dong: bool
    patient_id: UUID | None = None


class AdminUserCreate(BaseModel):
    ten_dang_nhap: str = Field(min_length=3, max_length=100)
    mat_khau: str = Field(min_length=8, max_length=256)
    ten_hien_thi: str = Field(min_length=1, max_length=200)
    vai_tro: str
    patient_id: UUID | None = None


class AdminUserPatch(BaseModel):
    dang_hoat_dong: bool


class AdminPatientOut(BaseModel):
    ma: UUID
    ma_benh_nhan: str
    ho_ten: str
    co_tai_khoan: bool


class GrantIn(BaseModel):
    quyen: str
