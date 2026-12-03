"""Public API của identity: đăng nhập, tra người dùng/bệnh nhân."""
from __future__ import annotations

from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.errors import Forbidden, NotFound
from src.core.security import AuthContext, encode_jwt, verify_password
from src.modules.identity import repository as repo
from src.modules.identity.schemas import PatientOut, TokenOut, UserOut


@contextmanager
def _scope(session: Session | None):
    if session is not None:
        yield session
    else:
        with UnitOfWork() as uow:
            yield uow.session


def login(session: Session, ten_dang_nhap: str, mat_khau: str) -> TokenOut:
    from src.modules.care import service as care_service  # lấy đợt đang mở để nhúng vào token

    user = repo.get_user_by_username(session, ten_dang_nhap)
    if user is None or not user.dang_hoat_dong or not verify_password(mat_khau, user.mat_khau_bam):
        raise Forbidden("Sai tên đăng nhập hoặc mật khẩu.")
    claims: dict = {"sub": str(user.ma), "role": user.vai_tro, "quyen_bo_sung": list(user.quyen_bo_sung or [])}
    if user.vai_tro == "benh_nhan":
        patient = repo.get_patient_by_user(session, user.ma)
        if patient is not None:
            claims["patient_id"] = str(patient.ma)
            ep = care_service.get_open_episode_info(session, patient.ma)
            if ep is not None:
                claims["ma_dot"] = str(ep["ma"])
    return TokenOut(access_token=encode_jwt(claims))


def get_me(ctx: AuthContext, session: Session | None = None) -> UserOut:
    with _scope(session) as s:
        user = repo.get_user(s, ctx.user_id)
        if user is None:
            raise NotFound("Không tìm thấy người dùng.")
        return UserOut.model_validate(user)


def get_patient(ctx: AuthContext, ma_benh_nhan: UUID, session: Session | None = None) -> PatientOut:
    """Bệnh nhân chỉ xem hồ sơ của mình; điều dưỡng/bác sĩ xem được; quản trị viên không mặc định."""
    if ctx.role == "benh_nhan":
        if ctx.patient_id != ma_benh_nhan:
            raise Forbidden("Chỉ được xem hồ sơ của chính mình.")
    elif ctx.role not in ("dieu_duong", "bac_si"):
        raise Forbidden("Không có quyền xem hồ sơ bệnh nhân.")
    with _scope(session) as s:
        patient = repo.get_patient(s, ma_benh_nhan)
        if patient is None:
            raise NotFound("Không tìm thấy bệnh nhân.")
        return PatientOut.model_validate(patient)


def list_patients(ctx: AuthContext, limit: int = 50, offset: int = 0, session: Session | None = None) -> list[PatientOut]:
    if ctx.role not in ("dieu_duong", "bac_si"):
        raise Forbidden("Không có quyền xem danh sách bệnh nhân.")
    with _scope(session) as s:
        return [PatientOut.model_validate(p) for p in repo.list_patients(s, limit, offset)]


def get_user_id_of_patient(session: Session, ma_benh_nhan: UUID) -> UUID | None:
    """Nội bộ (worker/thông báo): tài khoản gắn với bệnh nhân, nếu có."""
    patient = repo.get_patient(session, ma_benh_nhan)
    return patient.ma_tai_khoan if patient else None


def create_user(ctx: AuthContext, *args, **kwargs):
    """Quản trị viên tạo tài khoản. TODO: chưa đặc tả UC riêng."""
    raise NotImplementedError("TODO")


def grant_extra_permission(ctx: AuthContext, ma_user: UUID, quyen: str):
    """Cấp `tiep_nhan` / `duyet_nguon`. TODO."""
    raise NotImplementedError("TODO")
