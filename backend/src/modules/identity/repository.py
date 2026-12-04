from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.modules.identity.models import Patient, User


def get_user_by_username(session: Session, ten_dang_nhap: str) -> User | None:
    return session.scalar(select(User).where(User.ten_dang_nhap == ten_dang_nhap))


def get_user(session: Session, ma: UUID) -> User | None:
    return session.get(User, ma)


def get_patient(session: Session, ma: UUID) -> Patient | None:
    return session.get(Patient, ma)


def get_patient_by_user(session: Session, ma_tai_khoan: UUID) -> Patient | None:
    return session.scalar(select(Patient).where(Patient.ma_tai_khoan == ma_tai_khoan))


def list_patients(session: Session, limit: int = 50, offset: int = 0) -> list[Patient]:
    return list(session.scalars(select(Patient).order_by(Patient.ho_ten).limit(limit).offset(offset)))


def list_active_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).where(User.dang_hoat_dong.is_(True)).order_by(User.vai_tro, User.ten_hien_thi)))


def add_user(session: Session, **kw) -> User:
    user = User(**kw)
    session.add(user)
    session.flush()
    return user


def list_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.vai_tro, User.ten_hien_thi)))


def get_patient_by_code(session: Session, ma_benh_nhan: str) -> Patient | None:
    return session.scalar(select(Patient).where(Patient.ma_benh_nhan == ma_benh_nhan))


def add_patient(session: Session, **kw) -> Patient:
    p = Patient(**kw)
    session.add(p)
    session.flush()
    return p
