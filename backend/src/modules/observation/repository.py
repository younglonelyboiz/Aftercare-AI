from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import Date, and_, cast, func, select
from sqlalchemy.orm import Session

from src.modules.observation.models import MedicationLog, Observation


def get_observation(session: Session, ma: UUID) -> Observation | None:
    return session.get(Observation, ma)


def find_by_key(session: Session, nguoi_gui: UUID, khoa: str) -> Observation | None:
    return session.scalar(select(Observation).where(Observation.nguoi_gui == nguoi_gui, Observation.khoa_chong_trung == khoa))


def add_observation(session: Session, **kw) -> Observation:
    obs = Observation(**kw)
    session.add(obs)
    session.flush()
    return obs


def list_observations(session: Session, ma_dot: UUID, limit: int = 50) -> list[Observation]:
    return list(session.scalars(
        select(Observation).where(Observation.ma_dot == ma_dot).order_by(Observation.tao_luc.desc()).limit(limit)
    ))


def has_checkin_on(session: Session, ma_dot: UUID, ngay: date) -> bool:
    return session.scalar(
        select(Observation.ma).where(Observation.ma_dot == ma_dot, Observation.loai == "checkin",
                                     Observation.ngay_lich == ngay).limit(1)
    ) is not None


def last_observation(session: Session, ma_dot: UUID) -> Observation | None:
    return session.scalar(select(Observation).where(Observation.ma_dot == ma_dot).order_by(Observation.tao_luc.desc()).limit(1))


def find_log_by_key(session: Session, nguoi_gui: UUID, khoa: str) -> MedicationLog | None:
    return session.scalar(select(MedicationLog).where(MedicationLog.nguoi_gui == nguoi_gui, MedicationLog.khoa_chong_trung == khoa))


def find_scheduled_log(session: Session, ma_dot: UUID, med_key: str, ngay: date, gio: str) -> MedicationLog | None:
    return session.scalar(select(MedicationLog).where(
        MedicationLog.ma_dot == ma_dot, MedicationLog.med_key == med_key, MedicationLog.cach_dung == "theo_lich",
        MedicationLog.ngay_du_kien == ngay, MedicationLog.gio_du_kien == gio))


def add_log(session: Session, **kw) -> MedicationLog:
    log = MedicationLog(**kw)
    session.add(log)
    session.flush()
    return log


def list_logs(session: Session, ma_dot: UUID, ngay: date | None = None,
              tu_ngay: date | None = None, den_ngay: date | None = None) -> list[MedicationLog]:
    q = select(MedicationLog).where(MedicationLog.ma_dot == ma_dot)
    if ngay is not None:
        q = q.where(MedicationLog.ngay_du_kien == ngay)
    if tu_ngay is not None or den_ngay is not None:
        # Thuốc khi cần không có ngay_du_kien: lấy ngày (giờ Việt Nam) của lúc dùng thực tế.
        day = func.coalesce(MedicationLog.ngay_du_kien,
                            cast(func.timezone("Asia/Ho_Chi_Minh", MedicationLog.dung_thuc_te_luc), Date))
        conds = [day >= tu_ngay] if tu_ngay is not None else []
        if den_ngay is not None:
            conds.append(day <= den_ngay)
        q = q.where(and_(*conds))
    return list(session.scalars(q.order_by(MedicationLog.ngay_du_kien, MedicationLog.gio_du_kien, MedicationLog.tao_luc)))


def get_log(session: Session, ma: UUID) -> MedicationLog | None:
    return session.get(MedicationLog, ma)

