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
