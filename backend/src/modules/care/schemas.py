"""DTO + schema Pydantic cho `care_plans.noi_dung` (DATABASE_DESIGN 2.1)."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ChiSoNen(BaseModel):
    """Thiếu chỉ số nền để None, không mặc định 500/98."""
    pef: int | None = None
    spo2: int | None = None
    nguon: str | None = None
    xac_nhan_luc: str | None = None


class Thuoc(BaseModel):
    med_key: str
    ten: str
    lieu: str
    cach_dung: Literal["theo_lich", "khi_can"]
    gio: list[str] = Field(default_factory=list)       # chỉ cho theo_lich
    tu_ngay: date | None = None
    den_ngay: date | None = None                       # None = theo đợt
    dieu_kien: str | None = None                       # chỉ cho khi_can

    @field_validator("gio")
    @classmethod
    def _gio_hhmm(cls, v: list[str]) -> list[str]:
        for g in v:
            if not _HHMM.match(g):
                raise ValueError(f"gio phai dang HH:MM: {g}")
        return v

    @model_validator(mode="after")
    def _check(self) -> "Thuoc":
        if self.cach_dung == "theo_lich" and not self.gio:
            raise ValueError("thuoc theo_lich can it nhat mot gio")
        if self.cach_dung == "khi_can" and self.gio:
            raise ValueError("thuoc khi_can khong co gio co dinh")
        if self.tu_ngay and self.den_ngay and self.den_ngay < self.tu_ngay:
            raise ValueError(f"{self.ten}: ngay ket thuc phai tu ngay bat dau tro di")
        return self


class TheoDoi(BaseModel):
    gio: str
    moi_n_ngay: int = Field(1, ge=1)
    nguong_mat_phan_hoi_ngay: int = Field(2, ge=1)

    @field_validator("gio")
    @classmethod
    def _gio_hhmm(cls, v: str) -> str:
        if not _HHMM.match(v):
            raise ValueError("gio phai dang HH:MM")
        return v


class Nguong(BaseModel):
    """Ngưỡng sàng lọc riêng do bác sĩ ghi. Khoảng cho phép do engine kiểm (asthma_v1.yaml params)."""
    pef_do_pct: int | None = None
    pef_vang_pct: int | None = None
    spo2_do: int | None = None
    spo2_vang: int | None = None


class HuongDanHanhDong(BaseModel):
    xanh: str | None = None
    vang: str | None = None
    do: str | None = None


class CarePlanContent(BaseModel):
    mui_gio: str = "Asia/Ho_Chi_Minh"
    chi_so_nen: ChiSoNen = Field(default_factory=ChiSoNen)
    thuoc: list[Thuoc] = Field(default_factory=list)
    theo_doi: TheoDoi | None = None
    nguong: Nguong | None = None
    huong_dan_hanh_dong: HuongDanHanhDong = Field(default_factory=HuongDanHanhDong)
    huong_dan_khac: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_med_keys(self) -> "CarePlanContent":
        keys = [t.med_key for t in self.thuoc]
        if len(keys) != len(set(keys)):
            raise ValueError("med_key phai duy nhat trong ke hoach")
        return self

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class EpisodeCreate(BaseModel):
    ma_benh_nhan: UUID
    ma_bac_si_phu_trach: UUID
    ly_do_bat_dau: Literal["SAU_XUAT_VIEN", "SAU_TAI_KHAM"]
    ket_thuc_du_kien: date | None = None


class EpisodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: UUID
    ma_benh_nhan: UUID
    ma_bac_si_phu_trach: UUID
    ly_do_bat_dau: str
    trang_thai: str
    bat_dau_luc: datetime | None = None
    ket_thuc_du_kien: date | None = None


class PlanDraftIn(BaseModel):
    noi_dung: CarePlanContent
    ly_do_thay_doi: str | None = None


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    ma_dot: UUID
    phien_ban: int
    trang_thai: str
    noi_dung: dict[str, Any]
    duyet_luc: datetime | None = None


class ExtendIn(BaseModel):
    ket_thuc_du_kien: date
    ly_do: str


class EndIn(BaseModel):
    ly_do: str


class FollowUpIn(BaseModel):
    """Bác sĩ phụ trách đặt / đổi lịch tái khám. Giờ không kèm múi giờ hiểu là giờ Việt Nam."""
    tai_kham_luc: datetime
    noi_tai_kham: str | None = Field(default=None, max_length=300)
    ghi_chu: str | None = Field(default=None, max_length=1000)
    ly_do: str | None = None                           # bắt buộc khi đổi lịch đã có (kiểm ở service)


class ChangeDoctorIn(BaseModel):
    ma_bac_si: UUID


class NewPatientIn(BaseModel):
    ma_benh_nhan: str = Field(min_length=1, max_length=50)
    ho_ten: str = Field(min_length=1, max_length=200)
    ngay_sinh: date | None = None
    so_dien_thoai: str | None = None


class DischargeIn(BaseModel):
    """Xuất viện: bác sĩ chốt kế hoạch ngay lúc bệnh nhân về nhà (UC tiếp nhận + duyệt kế hoạch gộp một bước).
    Chọn hồ sơ có sẵn (`ma_benh_nhan`) hoặc tạo mới (`benh_nhan_moi`)."""
    ma_benh_nhan: UUID | None = None
    benh_nhan_moi: NewPatientIn | None = None
    ket_thuc_du_kien: date | None = None
    tai_kham: FollowUpIn | None = None                 # lịch tái khám hẹn trên giấy ra viện (tùy chọn)
    noi_dung: CarePlanContent
    ten_dang_nhap: str | None = Field(default=None, min_length=3, max_length=100)  # cấp tài khoản nếu chưa có

    @model_validator(mode="after")
    def _one_patient(self) -> "DischargeIn":
        if (self.ma_benh_nhan is None) == (self.benh_nhan_moi is None):
            raise ValueError("chon dung mot: ma_benh_nhan hoac benh_nhan_moi")
        return self
