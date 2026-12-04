"""DTO + schema Pydantic cho `observations.du_lieu` (DATABASE_DESIGN 2.2, nguồn chuẩn: screening/asthma_v1.yaml `fields`).

Mỗi trường: {trang_thai, gia_tri?, nguon}. `chua_do`/`khong_co_thiet_bi`/`chua_tra_loi` KHÔNG mang gia_tri
(tách "chưa đo" khỏi 0/false).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, create_model, model_validator

TrangThai = Literal["co_du_lieu", "chua_do", "khong_co_thiet_bi", "chua_tra_loi"]
Nguon = Literal["benh_nhan_khai", "ai_trich_xuat"]

KHO_THO = ("khong", "khi_gang_suc", "khi_nghi", "kho_noi_kho_di")
HOAT_DONG = ("binh_thuong", "han_che_mot_phan", "khong_lam_duoc")

# (kiểu, min, max) hoặc ("enum", values); khớp asthma_v1.yaml `fields` (có test đối chiếu).
FIELD_SPECS: dict[str, tuple] = {
    "pef": ("int", 50, 900),
    "spo2": ("int", 50, 100),
    "kho_tho": ("enum", KHO_THO),
    "ho": ("bool",),
    "kho_khe": ("bool",),
    "tuc_nguc": ("bool",),
    "thuc_giac_dem": ("bool",),
    "trieu_chung_sang": ("bool",),
    "nang_len_nhanh": ("bool",),
    "hoat_dong": ("enum", HOAT_DONG),
    "so_nhat_cat_con": ("int", 0, 100),
    "cat_con_khong_do": ("bool",),
    "can_cat_con_lai_3h": ("bool",),
    "tim_moi": ("bool",),
    "lo_mo": ("bool",),
    "so_ngay_trieu_chung_7n": ("int", 0, 7),
    "so_ngay_cat_con_7n": ("int", 0, 7),
}


class Reading(BaseModel):
    trang_thai: TrangThai
    gia_tri: Any = None
    nguon: Nguon | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "Reading":
        if self.trang_thai == "co_du_lieu":
            if self.gia_tri is None:
                raise ValueError("co_du_lieu can gia_tri")
            if self.nguon is None:
                raise ValueError("co_du_lieu can nguon")
        elif self.gia_tri is not None:
            raise ValueError(f"{self.trang_thai} khong duoc co gia_tri")
        return self


def _check_value(name: str, spec: tuple, value: Any) -> None:
    kind = spec[0]
    if kind == "bool":
        ok = isinstance(value, bool)
    elif kind == "int":
        ok = isinstance(value, int) and not isinstance(value, bool) and spec[1] <= value <= spec[2]
    else:
        ok = value in spec[1]
    if not ok:
        raise ValueError(f"{name}: gia tri khong hop le: {value!r}")


class _DuLieuBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _values(self):
        for name, spec in FIELD_SPECS.items():
            r = getattr(self, name)
            if r is not None and r.trang_thai == "co_du_lieu":
                _check_value(name, spec, r.gia_tri)
        return self

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


DuLieu = create_model("DuLieu", __base__=_DuLieuBase, **{n: (Reading | None, None) for n in FIELD_SPECS})


def normalize_chat(raw: dict[str, Any]) -> dict[str, Any]:
    """Chuẩn hóa đầu ra trích xuất của LLM (A12): giá trị trần -> co_du_lieu/ai_trich_xuat; None -> chua_tra_loi.

    Trường thuộc tính ai_trich_xuat dù LLM tự ghi `nguon` khác (LLM không được mạo danh bệnh nhân khai).
    """
    out: dict[str, Any] = {}
    for name, item in raw.items():
        if isinstance(item, dict) and "trang_thai" in item:
            fixed = dict(item)
            if fixed["trang_thai"] == "co_du_lieu":
                fixed["nguon"] = "ai_trich_xuat"
            out[name] = fixed
        elif item is None:
            out[name] = {"trang_thai": "chua_tra_loi"}
        else:
            out[name] = {"trang_thai": "co_du_lieu", "gia_tri": item, "nguon": "ai_trich_xuat"}
    return out


class MedicationTickIn(BaseModel):
    med_key: str
    ngay_du_kien: date | None = None      # theo_lich bắt buộc
    gio_du_kien: str | None = None        # theo_lich bắt buộc, phải thuộc plan.gio
    dung_thuc_te_luc: datetime | None = None   # None = bây giờ; tick bù ghi giờ xác nhận thật


class CheckinIn(BaseModel):
    du_lieu: dict[str, Any]
    ngay_lich: date
    khoa_chong_trung: str
    thuoc: list[MedicationTickIn] = []
    loi_ke_goc: str | None = None


class SymptomIn(BaseModel):
    du_lieu: dict[str, Any]
    khoa_chong_trung: str
    loi_ke_goc: str | None = None
    quan_sat_luc: datetime | None = None


class MedicationCorrectIn(BaseModel):
    dung_thuc_te_luc: datetime


class FollowupIn(BaseModel):
    du_lieu: dict[str, Any]


class ObservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: UUID
    ma_dot: UUID
    loai: str
    nguon: str
    du_lieu: dict[str, Any]
    ngay_lich: date | None = None
    tao_luc: datetime
