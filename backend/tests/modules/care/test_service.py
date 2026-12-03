from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.core.errors import Forbidden, NotFound
from src.core.security import AuthContext
from src.modules.care import schedule, service
from src.modules.care.schemas import CarePlanContent

PATIENT, DOC, DOT, PLAN_ID = uuid4(), uuid4(), uuid4(), uuid4()
EP = {"ma": DOT, "ma_benh_nhan": PATIENT, "ma_bac_si_phu_trach": DOC, "trang_thai": "dang_theo_doi"}
PLAN = {"id": PLAN_ID, "ma_dot": DOT, "phien_ban": 2, "trang_thai": "da_duyet", "noi_dung": {"thuoc": []}, "duyet_luc": None}


@pytest.fixture
def patched(monkeypatch):
    monkeypatch.setattr(service, "get_episode_info", lambda s, ma: EP if ma == DOT else (_ for _ in ()).throw(NotFound()))
    monkeypatch.setattr(service, "get_active_plan_internal", lambda s, ma: PLAN)


def ctx(role, **kw):
    return AuthContext(user_id=kw.pop("user_id", uuid4()), role=role, **kw)


def test_active_plan_allowed(patched):
    for c in (ctx("benh_nhan", patient_id=PATIENT), ctx("dieu_duong"), ctx("bac_si", user_id=DOC)):
        plan = service.get_active_plan(c, DOT, session=object())
        assert plan["id"] == PLAN_ID and plan["phien_ban"] == 2 and "noi_dung" in plan


@pytest.mark.parametrize("c", [ctx("benh_nhan", patient_id=uuid4()), ctx("bac_si"), ctx("quan_tri_vien")])
def test_active_plan_forbidden(patched, c):
    with pytest.raises(Forbidden):
        service.get_active_plan(c, DOT, session=object())


def test_active_plan_unknown_episode(patched):
    with pytest.raises(NotFound):
        service.get_active_plan(ctx("dieu_duong"), uuid4(), session=object())


def test_create_episode_requires_tiep_nhan():
    from src.modules.care.schemas import EpisodeCreate
    body = EpisodeCreate(ma_benh_nhan=PATIENT, ma_bac_si_phu_trach=DOC, ly_do_bat_dau="SAU_XUAT_VIEN")
    with pytest.raises(Forbidden):
        service.create_episode(ctx("dieu_duong"), body, session=object())


def test_draft_plan_only_attending_doctor(patched):
    with pytest.raises(Forbidden):
        service.draft_plan(ctx("bac_si"), DOT, CarePlanContent(), session=object())


def test_plan_schema_rules():
    base = {"med_key": "a", "ten": "A", "lieu": "1"}
    with pytest.raises(ValidationError):
        CarePlanContent(thuoc=[{**base, "cach_dung": "theo_lich"}])             # thiếu giờ
    with pytest.raises(ValidationError):
        CarePlanContent(thuoc=[{**base, "cach_dung": "theo_lich", "gio": ["8h"]}])
    with pytest.raises(ValidationError):
        CarePlanContent(thuoc=[{**base, "cach_dung": "khi_can"}, {**base, "cach_dung": "khi_can"}])  # trùng med_key
    ok = CarePlanContent(thuoc=[{**base, "cach_dung": "theo_lich", "gio": ["08:00", "20:00"]}])
    assert ok.to_json()["chi_so_nen"]["pef"] is None        # không mặc định 500/98


def test_schedule():
    nd = {"thuoc": [
        {"med_key": "s", "cach_dung": "theo_lich", "gio": ["20:00", "08:00"], "tu_ngay": "2026-12-01", "den_ngay": None},
        {"med_key": "v", "cach_dung": "khi_can"},
        {"med_key": "old", "cach_dung": "theo_lich", "gio": ["09:00"], "den_ngay": "2026-12-02"}],
        "theo_doi": {"gio": "19:00", "moi_n_ngay": 2}}
    assert schedule.medication_slots(nd, date(2026, 12, 4)) == [("s", "08:00"), ("s", "20:00")]
    assert schedule.medication_slots(nd, date(2026, 11, 30)) == [("old", "09:00")]
    assert schedule.checkin_dates(nd, date(2026, 12, 1), date(2026, 12, 6)) == [date(2026, 12, 1), date(2026, 12, 3), date(2026, 12, 5)]
