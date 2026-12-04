"""Kiểm tra quyền theo vai trò (A02). Hàm thuần, không truy cập DB: service của module khác
tự tra đợt rồi truyền `ma_benh_nhan` / `ma_bac_si_phu_trach` vào đây.

Theo 03-USE_CASES: bệnh nhân chỉ của mình; điều dưỡng trong đội chung; bác sĩ trong đợt phụ trách;
quản trị viên không mặc định đọc hồ sơ y tế.
"""
from __future__ import annotations

from uuid import UUID

from src.core.errors import Forbidden
from src.core.security import AuthContext


def can_read_episode(ctx: AuthContext, *, ma_benh_nhan: UUID, ma_bac_si_phu_trach: UUID) -> bool:
    if ctx.role == "benh_nhan":
        return ctx.patient_id is not None and ctx.patient_id == ma_benh_nhan
    if ctx.role == "dieu_duong":
        return True
    if ctx.role == "bac_si":
        return ctx.user_id == ma_bac_si_phu_trach
    return False  # quan_tri_vien: không mặc định


def ensure_can_read_episode(ctx: AuthContext, *, ma_benh_nhan: UUID, ma_bac_si_phu_trach: UUID) -> None:
    if not can_read_episode(ctx, ma_benh_nhan=ma_benh_nhan, ma_bac_si_phu_trach=ma_bac_si_phu_trach):
        raise Forbidden("Không có quyền xem đợt theo dõi này.")


def ensure_patient_owns(ctx: AuthContext, *, ma_benh_nhan: UUID) -> None:
    """Hành động khai báo (check-in, triệu chứng, tick thuốc): chỉ bệnh nhân của chính đợt đó."""
    if ctx.role != "benh_nhan" or ctx.patient_id is None or ctx.patient_id != ma_benh_nhan:
        raise Forbidden("Chỉ bệnh nhân của đợt này được thực hiện thao tác này.")


def ensure_attending_doctor(ctx: AuthContext, *, ma_bac_si_phu_trach: UUID) -> None:
    if ctx.role != "bac_si" or ctx.user_id != ma_bac_si_phu_trach:
        raise Forbidden("Chỉ bác sĩ phụ trách đợt được thực hiện thao tác này.")


def ensure_role(ctx: AuthContext, *roles: str) -> None:
    if ctx.role not in roles:
        raise Forbidden(f"Vai trò {ctx.role} không được phép.")


def ensure_extra(ctx: AuthContext, quyen: str) -> None:
    if quyen not in ctx.quyen_bo_sung:
        raise Forbidden(f"Thiếu quyền bổ sung: {quyen}.")
