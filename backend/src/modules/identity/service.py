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
    AdminPatientOut, AdminUserOut, DemoAccount, DemoAccountsOut, MeOut, PatientOut, TokenOut, UserOut,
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


def get_display_names(session: Session, ids: set[UUID]) -> dict[UUID, tuple[str, str]]:
    """Nội bộ (chat): ma -> (ten_hien_thi, vai_tro) của nhân viên gửi tin."""
    out = {}
    for ma in ids:
        u = repo.get_user(session, ma)
        if u is not None:
            out[ma] = (u.ten_hien_thi, u.vai_tro)
    return out


def get_user_id_of_patient(session: Session, ma_benh_nhan: UUID) -> UUID | None:
    """Nội bộ (worker/thông báo): tài khoản gắn với bệnh nhân, nếu có."""
    patient = repo.get_patient(session, ma_benh_nhan)
    return patient.ma_tai_khoan if patient else None


def _ensure_admin(ctx: AuthContext) -> None:
    if ctx.role != "quan_tri_vien":
        raise Forbidden("Chỉ quản trị viên được quản lý tài khoản.")


def create_user(ctx: AuthContext, ten_dang_nhap: str = "", mat_khau: str = "", ten_hien_thi: str = "",
                vai_tro: str = "", *, patient_id: UUID | None = None, session: Session | None = None) -> UserOut:
    """Quản trị viên tạo tài khoản. Quyền bổ sung mặc định rỗng (cấp riêng bằng grant_extra_permission).
    Tài khoản bệnh nhân có thể gắn với hồ sơ `patients` chưa có tài khoản (`patient_id`)."""
    data = dict(ten_dang_nhap=ten_dang_nhap, mat_khau=mat_khau, ten_hien_thi=ten_hien_thi, vai_tro=vai_tro)
    missing = [n for n, v in data.items() if not v]
    if missing:
        raise Invalid(f"Thiếu trường: {', '.join(missing)}.")
    _ensure_admin(ctx)
    if vai_tro not in VAI_TRO:
        raise Invalid(f"vai_tro không hợp lệ: {vai_tro}.")
    if patient_id is not None and vai_tro != "benh_nhan":
        raise Invalid("Chỉ tài khoản bệnh nhân được gắn hồ sơ bệnh nhân.")
    with _scope(session) as s:
        if repo.get_user_by_username(s, ten_dang_nhap) is not None:
            raise Conflict("Tên đăng nhập đã tồn tại.")
        patient = None
        if patient_id is not None:
            patient = repo.get_patient(s, patient_id)
            if patient is None:
                raise NotFound("Không tìm thấy hồ sơ bệnh nhân.")
            if patient.ma_tai_khoan is not None:
                raise Conflict("Hồ sơ bệnh nhân này đã có tài khoản.")
        user = repo.add_user(s, ten_dang_nhap=ten_dang_nhap, mat_khau_bam=hash_password(mat_khau),
                             ten_hien_thi=ten_hien_thi, vai_tro=vai_tro, quyen_bo_sung=[], dang_hoat_dong=True)
        if patient is not None:
            patient.ma_tai_khoan = user.ma
            s.flush()
        return UserOut.model_validate(user)


def list_users_admin(ctx: AuthContext, session: Session | None = None) -> list[AdminUserOut]:
    _ensure_admin(ctx)
    with _scope(session) as s:
        out = []
        for u in repo.list_users(s):
            p = repo.get_patient_by_user(s, u.ma) if u.vai_tro == "benh_nhan" else None
            out.append(AdminUserOut(ma=u.ma, ten_dang_nhap=u.ten_dang_nhap, ten_hien_thi=u.ten_hien_thi,
                                    vai_tro=u.vai_tro, quyen_bo_sung=list(u.quyen_bo_sung or []),
                                    dang_hoat_dong=u.dang_hoat_dong, patient_id=p.ma if p else None))
        return out


def set_user_active(ctx: AuthContext, ma_user: UUID, dang_hoat_dong: bool, session: Session | None = None) -> UserOut:
    """Khóa / mở khóa tài khoản. Không tự khóa chính mình. get_ctx tra DB nên khóa có hiệu lực ngay."""
    _ensure_admin(ctx)
    if ma_user == ctx.user_id and not dang_hoat_dong:
        raise Invalid("Không thể tự khóa tài khoản của mình.")
    with _scope(session) as s:
        user = repo.get_user(s, ma_user)
        if user is None:
            raise NotFound("Không tìm thấy người dùng.")
        user.dang_hoat_dong = dang_hoat_dong
        s.flush()
        return UserOut.model_validate(user)


def list_patients_for_admin(ctx: AuthContext, session: Session | None = None) -> list[AdminPatientOut]:
    """Chỉ tên + mã + đã có tài khoản chưa (để gắn tài khoản); không lộ dữ liệu lâm sàng."""
    _ensure_admin(ctx)
    with _scope(session) as s:
        return [AdminPatientOut(ma=p.ma, ma_benh_nhan=p.ma_benh_nhan, ho_ten=p.ho_ten,
                                co_tai_khoan=p.ma_tai_khoan is not None)
                for p in repo.list_patients(s, limit=500, offset=0)]


def grant_extra_permission(ctx: AuthContext, ma_user: UUID, quyen: str):
    """Quản trị viên cấp `tiep_nhan` / `duyet_nguon` cho nhân viên (không cấp cho bệnh nhân). Idempotent. Trả UserOut."""
    _ensure_admin(ctx)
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


# ---- Nội bộ cho use case xuất viện (care.discharge); người gọi đã kiểm quyền bác sĩ ----

def find_patient_id(session: Session, ma: UUID | None = None, ma_benh_nhan: str | None = None) -> UUID | None:
    p = repo.get_patient(session, ma) if ma else repo.get_patient_by_code(session, ma_benh_nhan or "")
    return p.ma if p else None


def create_patient_record(session: Session, *, ma_benh_nhan: str, ho_ten: str, ngay_sinh=None,
                          so_dien_thoai: str | None = None) -> UUID:
    if repo.get_patient_by_code(session, ma_benh_nhan) is not None:
        raise Conflict(f"Mã bệnh nhân {ma_benh_nhan} đã tồn tại.")
    return repo.add_patient(session, ma_benh_nhan=ma_benh_nhan, ho_ten=ho_ten, ngay_sinh=ngay_sinh,
                            so_dien_thoai=so_dien_thoai).ma


def issue_patient_account(session: Session, ma_benh_nhan: UUID, ten_dang_nhap: str) -> dict | None:
    """Cấp tài khoản cho hồ sơ chưa có tài khoản, mật khẩu tạm ngẫu nhiên (chỉ trả về một lần).
    Hồ sơ đã có tài khoản -> None (bệnh nhân dùng tài khoản cũ)."""
    import secrets

    patient = repo.get_patient(session, ma_benh_nhan)
    if patient is None:
        raise NotFound("Không tìm thấy hồ sơ bệnh nhân.")
    if patient.ma_tai_khoan is not None:
        return None
    if repo.get_user_by_username(session, ten_dang_nhap) is not None:
        raise Conflict("Tên đăng nhập đã tồn tại.")
    mat_khau_tam = secrets.token_urlsafe(6)
    user = repo.add_user(session, ten_dang_nhap=ten_dang_nhap, mat_khau_bam=hash_password(mat_khau_tam),
                         ten_hien_thi=patient.ho_ten, vai_tro="benh_nhan", quyen_bo_sung=[], dang_hoat_dong=True)
    patient.ma_tai_khoan = user.ma
    session.flush()
    return {"ten_dang_nhap": ten_dang_nhap, "mat_khau_tam": mat_khau_tam}


def patient_brief(session: Session, ma: UUID) -> dict | None:
    p = repo.get_patient(session, ma)
    return {"ma": p.ma, "ma_benh_nhan": p.ma_benh_nhan, "ho_ten": p.ho_ten, "co_tai_khoan": p.ma_tai_khoan is not None} if p else None
