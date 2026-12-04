"""Public API của identity: đăng nhập, tra người dùng/bệnh nhân."""
from __future__ import annotations

from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.config import get_settings
from src.core.errors import Conflict, DomainError, Forbidden, NotFound, Unauthorized
from src.core.security import AuthContext, encode_jwt, hash_password, verify_password
from src.modules.identity import repository as repo
from src.modules.identity.schemas import (
    DemoAccount, DemoAccountsOut, MeOut, PatientOut, TokenOut, UserOut,
)


VAI_TRO = ("benh_nhan", "dieu_duong", "bac_si", "quan_tri_vien")
QUYEN_BO_SUNG = ("tiep_nhan", "duyet_nguon")


class Invalid(DomainError):
    status_code = 422
    code = "invalid"


@contextmanager
def _scope(session: Session | None):
    if session is not None:
        yield session
    else:
        with UnitOfWork() as uow:
            yield uow.session


def _session_info(session: Session, user) -> MeOut:
    """Ngữ cảnh phiên lấy từ DB: bệnh nhân gắn với tài khoản và đợt đang mở."""
    from src.modules.care import service as care_service

    patient_id = ma_dot = None
    if user.vai_tro == "benh_nhan":
        patient = repo.get_patient_by_user(session, user.ma)
        if patient is not None:
            patient_id = patient.ma
            ep = care_service.get_open_episode_info(session, patient.ma)
            if ep is not None:
                ma_dot = ep["ma"]
    return MeOut(ma=user.ma, ten_dang_nhap=user.ten_dang_nhap, ten_hien_thi=user.ten_hien_thi,
                 vai_tro=user.vai_tro, quyen_bo_sung=list(user.quyen_bo_sung or []),
                 patient_id=patient_id, ma_dot=ma_dot)


def _issue(session: Session, user) -> TokenOut:
    me = _session_info(session, user)
    claims: dict = {"sub": str(me.ma), "role": me.vai_tro, "quyen_bo_sung": me.quyen_bo_sung}
    if me.patient_id:
        claims["patient_id"] = str(me.patient_id)
    if me.ma_dot:
        claims["ma_dot"] = str(me.ma_dot)
    return TokenOut(access_token=encode_jwt(claims), user=me)


def login(session: Session, ten_dang_nhap: str, mat_khau: str) -> TokenOut:
    user = repo.get_user_by_username(session, ten_dang_nhap)
    if user is None or not user.dang_hoat_dong or not verify_password(mat_khau, user.mat_khau_bam):
        raise Forbidden("Sai tên đăng nhập hoặc mật khẩu.")
    return _issue(session, user)


def resolve_ctx(ctx: AuthContext, session: Session | None = None) -> AuthContext:
    """Resolver cho core.security.get_ctx: tài khoản phải còn hoạt động; vai trò, quyền,
    bệnh nhân và đợt đang mở lấy theo DB (token cũ không giữ đợt đã đóng)."""
    with _scope(session) as s:
        user = repo.get_user(s, ctx.user_id)
        if user is None or not user.dang_hoat_dong:
            raise Unauthorized("Tài khoản không còn hoạt động.")
        me = _session_info(s, user)
    return AuthContext(user_id=me.ma, role=me.vai_tro, patient_id=me.patient_id, ma_dot=me.ma_dot,
                       quyen_bo_sung=tuple(me.quyen_bo_sung))


def demo_accounts(session: Session) -> DemoAccountsOut:
    if not get_settings().DEMO_MODE:
        return DemoAccountsOut(enabled=False)
    out = []
    for u in repo.list_active_users(session):
        p = repo.get_patient_by_user(session, u.ma) if u.vai_tro == "benh_nhan" else None
        out.append(DemoAccount(ma=u.ma, ten_dang_nhap=u.ten_dang_nhap, ten_hien_thi=u.ten_hien_thi,
                               vai_tro=u.vai_tro, patient_id=p.ma if p else None))
    return DemoAccountsOut(enabled=True, accounts=out)


def demo_login(session: Session, ma: UUID) -> TokenOut:
    """Chỉ khi DEMO_MODE: vào tài khoản mẫu không cần mật khẩu."""
    if not get_settings().DEMO_MODE:
        raise Forbidden("Chế độ demo đang tắt.")
    user = repo.get_user(session, ma)
    if user is None or not user.dang_hoat_dong:
        raise NotFound("Không tìm thấy tài khoản.")
    return _issue(session, user)


def get_me_session(ctx: AuthContext, session: Session | None = None) -> MeOut:
    with _scope(session) as s:
        user = repo.get_user(s, ctx.user_id)
        if user is None:
            raise NotFound("Không tìm thấy người dùng.")
        return _session_info(s, user)


def _with_episode(session: Session, patient) -> PatientOut:
    from src.modules.care import service as care_service

    ep = care_service.get_open_episode_info(session, patient.ma)
    return PatientOut.model_validate(patient).model_copy(update={"ma_dot_dang_mo": ep["ma"] if ep else None})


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
        return _with_episode(s, patient)


def list_patients(ctx: AuthContext, limit: int = 50, offset: int = 0, session: Session | None = None) -> list[PatientOut]:
    if ctx.role not in ("dieu_duong", "bac_si"):
        raise Forbidden("Không có quyền xem danh sách bệnh nhân.")
    with _scope(session) as s:
        return [_with_episode(s, p) for p in repo.list_patients(s, limit, offset)]


def get_user_id_of_patient(session: Session, ma_benh_nhan: UUID) -> UUID | None:
    """Nội bộ (worker/thông báo): tài khoản gắn với bệnh nhân, nếu có."""
    patient = repo.get_patient(session, ma_benh_nhan)
    return patient.ma_tai_khoan if patient else None


def create_user(ctx: AuthContext, *args, **kwargs):
    """Quản trị viên tạo tài khoản. Tham số: ten_dang_nhap, mat_khau, ten_hien_thi, vai_tro (theo thứ tự hoặc theo tên),
    tùy chọn `session=`. Quyền bổ sung mặc định rỗng (cấp riêng bằng grant_extra_permission). Trả UserOut."""
    session = kwargs.pop("session", None)
    names = ("ten_dang_nhap", "mat_khau", "ten_hien_thi", "vai_tro")
    data = {**dict(zip(names, args)), **kwargs}
    missing = [n for n in names if not data.get(n)]
    if missing or len(data) != len(names):
        raise Invalid(f"Cần đủ và chỉ các trường: {', '.join(names)}.")
    if ctx.role != "quan_tri_vien":
        raise Forbidden("Chỉ quản trị viên được tạo tài khoản.")
    if data["vai_tro"] not in VAI_TRO:
        raise Invalid(f"vai_tro không hợp lệ: {data['vai_tro']}.")
    with _scope(session) as s:
        if repo.get_user_by_username(s, data["ten_dang_nhap"]) is not None:
            raise Conflict("Tên đăng nhập đã tồn tại.")
        user = repo.add_user(s, ten_dang_nhap=data["ten_dang_nhap"], mat_khau_bam=hash_password(data["mat_khau"]),
                             ten_hien_thi=data["ten_hien_thi"], vai_tro=data["vai_tro"], quyen_bo_sung=[],
                             dang_hoat_dong=True)
        return UserOut.model_validate(user)


def grant_extra_permission(ctx: AuthContext, ma_user: UUID, quyen: str):
    """Quản trị viên cấp `tiep_nhan` / `duyet_nguon` cho nhân viên (không cấp cho bệnh nhân). Idempotent. Trả UserOut."""
    if ctx.role != "quan_tri_vien":
        raise Forbidden("Chỉ quản trị viên được cấp quyền bổ sung.")
    if quyen not in QUYEN_BO_SUNG:
        raise Invalid(f"Quyền không hợp lệ: {quyen}.")
    with _scope(None) as s:
        user = repo.get_user(s, ma_user)
        if user is None:
            raise NotFound("Không tìm thấy người dùng.")
        if user.vai_tro == "benh_nhan":
            raise Invalid("Không cấp quyền bổ sung cho bệnh nhân.")
        if quyen not in (user.quyen_bo_sung or []):
            user.quyen_bo_sung = [*(user.quyen_bo_sung or []), quyen]
            s.flush()
        return UserOut.model_validate(user)
