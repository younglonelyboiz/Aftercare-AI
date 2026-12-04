from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.db import get_db
from src.core.security import SESSION_COOKIE, AuthContext, get_ctx
from src.modules.identity import service
from src.modules.identity.schemas import (
    AdminPatientOut, AdminUserCreate, AdminUserOut, AdminUserPatch, DemoAccountsOut, DemoLoginIn, GrantIn,
    LoginIn, MeOut, PatientOut, TokenOut, UserOut,
)

router = APIRouter(tags=["identity"])


def _set_cookie(response: Response, token: TokenOut) -> TokenOut:
    s = get_settings()
    response.set_cookie(SESSION_COOKIE, token.access_token, httponly=True, samesite="lax",
                        secure=s.COOKIE_SECURE, max_age=s.SESSION_HOURS * 3600, path="/")
    return token


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    return _set_cookie(response, service.login(db, body.ten_dang_nhap, body.mat_khau))


@router.post("/auth/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/auth/me", response_model=MeOut)
def auth_me(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_me_session(ctx, db)


@router.get("/auth/demo-accounts", response_model=DemoAccountsOut)
def demo_accounts(db: Session = Depends(get_db)):
    return service.demo_accounts(db)


@router.post("/auth/demo-login", response_model=TokenOut)
def demo_login(body: DemoLoginIn, response: Response, db: Session = Depends(get_db)):
    return _set_cookie(response, service.demo_login(db, body.ma))


@router.get("/me", response_model=UserOut)
def me(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_me(ctx, db)


@router.get("/patients", response_model=list[PatientOut])
def patients(limit: int = 50, offset: int = 0, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_patients(ctx, limit, offset, db)


@router.get("/patients/{ma_benh_nhan}", response_model=PatientOut)
def patient(ma_benh_nhan: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_patient(ctx, ma_benh_nhan, db)


# ---- Quản trị viên: tài khoản (không xem dữ liệu lâm sàng) ----

@router.get("/admin/users", response_model=list[AdminUserOut])
def admin_users(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_users_admin(ctx, db)


@router.post("/admin/users", response_model=UserOut, status_code=201)
def admin_create_user(body: AdminUserCreate, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.create_user(ctx, body.ten_dang_nhap, body.mat_khau, body.ten_hien_thi, body.vai_tro,
                              patient_id=body.patient_id, session=db)
    db.commit()
    return out


@router.patch("/admin/users/{ma}", response_model=UserOut)
def admin_patch_user(ma: UUID, body: AdminUserPatch, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.set_user_active(ctx, ma, body.dang_hoat_dong, db)
    db.commit()
    return out


@router.post("/admin/users/{ma}/permissions", response_model=UserOut)
def admin_grant(ma: UUID, body: GrantIn, ctx: AuthContext = Depends(get_ctx)):
    return service.grant_extra_permission(ctx, ma, body.quyen)


@router.get("/admin/patients", response_model=list[AdminPatientOut])
def admin_patients(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_patients_for_admin(ctx, db)
