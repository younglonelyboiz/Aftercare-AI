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


# ---- extend / end / change attending doctor ----
from datetime import datetime, timezone  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from src.core.errors import Conflict  # noqa: E402
from src.modules.care import repository as care_repo  # noqa: E402


@pytest.fixture
def ep_fake(monkeypatch):
    events = []
    ep = SimpleNamespace(ma=DOT, ma_benh_nhan=PATIENT, ma_bac_si_phu_trach=DOC, trang_thai="dang_theo_doi",
                         bat_dau_luc=None, ket_thuc_du_kien=date(2026, 12, 10), ket_thuc_luc=None,
                         tai_kham_luc=None, noi_tai_kham=None, ghi_chu_tai_kham=None)
    monkeypatch.setattr(care_repo, "get_episode", lambda s, ma: ep if ma == DOT else None)
    monkeypatch.setattr(service, "record_event", lambda s, loai, **kw: events.append((loai, kw)))
    s = SimpleNamespace(flush=lambda: None)
    return SimpleNamespace(ep=ep, events=events, s=s)


def test_extend_episode(ep_fake):
    out = service.extend_episode(ctx("bac_si", user_id=DOC), DOT, date(2026, 12, 20), "con ho", session=ep_fake.s)
    assert out["ket_thuc_du_kien"] == date(2026, 12, 20)
    loai, kw = ep_fake.events[0]
    assert loai == "GIA_HAN" and kw["chi_tiet"]["ket_thuc_du_kien_cu"] == "2026-12-10"


def test_extend_episode_rules(ep_fake):
    with pytest.raises(Forbidden):
        service.extend_episode(ctx("bac_si"), DOT, date(2026, 12, 20), "x", session=ep_fake.s)
    with pytest.raises(service.Invalid):
        service.extend_episode(ctx("bac_si", user_id=DOC), DOT, date(2026, 12, 10), "x", session=ep_fake.s)
    with pytest.raises(service.Invalid):
        service.extend_episode(ctx("bac_si", user_id=DOC), DOT, date(2026, 12, 20), " ", session=ep_fake.s)
    with pytest.raises(NotFound):
        service.extend_episode(ctx("bac_si", user_id=DOC), uuid4(), date(2026, 12, 20), "x", session=ep_fake.s)
    ep_fake.ep.trang_thai = "da_ket_thuc"
    with pytest.raises(Conflict):
        service.extend_episode(ctx("bac_si", user_id=DOC), DOT, date(2026, 12, 20), "x", session=ep_fake.s)
    assert ep_fake.events == []


def test_end_episode_closes_cases_and_notifications(ep_fake, monkeypatch):
    from src.modules.cases import service as cases_service
    monkeypatch.setattr(cases_service, "close_open_for_episode", lambda s, dot, ly_do, actor: 2)
    monkeypatch.setattr(service.notifications_service, "cancel_pending_for_episode", lambda s, dot: 5)
    out = service.end_episode(ctx("bac_si", user_id=DOC), DOT, "het benh", session=ep_fake.s)
    assert out["trang_thai"] == "da_ket_thuc" and ep_fake.ep.ket_thuc_luc is not None
    loai, kw = ep_fake.events[0]
    assert loai == "KET_THUC_DOT" and kw["chi_tiet"]["ho_so_da_dong"] == 2 and kw["chi_tiet"]["thong_bao_da_huy"] == 5
    with pytest.raises(Conflict):                       # không kết thúc hai lần
        service.end_episode(ctx("bac_si", user_id=DOC), DOT, "lai", session=ep_fake.s)


def test_end_episode_only_attending(ep_fake):
    with pytest.raises(Forbidden):
        service.end_episode(ctx("dieu_duong"), DOT, "x", session=ep_fake.s)
    assert ep_fake.ep.trang_thai == "dang_theo_doi"


def test_change_attending_doctor(ep_fake, monkeypatch):
    new = uuid4()
    monkeypatch.setattr(care_repo, "get_user_role", lambda s, ma: "bac_si" if ma == new else "dieu_duong")
    me = ctx("bac_si", user_id=DOC)
    with pytest.raises(service.Invalid):
        service.change_attending_doctor(me, DOT, DOC, session=ep_fake.s)             # trùng
    with pytest.raises(service.Invalid):
        service.change_attending_doctor(me, DOT, uuid4(), session=ep_fake.s)         # không phải bác sĩ
    with pytest.raises(Forbidden):
        service.change_attending_doctor(ctx("bac_si"), DOT, new, session=ep_fake.s)
    out = service.change_attending_doctor(me, DOT, new, session=ep_fake.s)
    assert out["ma_bac_si_phu_trach"] == new and ep_fake.events[0][0] == "DOI_BAC_SI"
    with pytest.raises(Forbidden):                      # bác sĩ cũ mất quyền
        service.change_attending_doctor(me, DOT, DOC, session=ep_fake.s)


def test_follow_up_reminders_offsets():
    from datetime import datetime, timedelta, timezone
    luc = datetime(2026, 12, 20, 1, 30, tzinfo=timezone.utc)
    out = schedule.follow_up_reminders(luc)
    assert [n for n, _ in out] == ["3d", "1d", "2h"]
    assert [luc - at for _, at in out] == [timedelta(days=3), timedelta(days=1), timedelta(hours=2)]
    assert schedule.follow_up_reminders(None) == []


def test_medication_end_before_start_rejected():
    from src.modules.care.schemas import Thuoc
    with pytest.raises(ValidationError):
        Thuoc(med_key="pred", ten="Prednisolone 5mg", lieu="8 viên", cach_dung="theo_lich", gio=["08:00"],
              tu_ngay=date(2026, 12, 10), den_ngay=date(2026, 12, 9))


def test_short_course_slots_only_within_dates():
    nd = {"thuoc": [{"med_key": "pred", "cach_dung": "theo_lich", "gio": ["08:00"],
                     "tu_ngay": "2026-12-10", "den_ngay": "2026-12-14"}]}
    assert schedule.medication_slots(nd, date(2026, 12, 9)) == []
    assert schedule.medication_slots(nd, date(2026, 12, 10)) == [("pred", "08:00")]
    assert schedule.medication_slots(nd, date(2026, 12, 14)) == [("pred", "08:00")]
    assert schedule.medication_slots(nd, date(2026, 12, 15)) == []


def test_render_plan_mentions_medication_dates_in_separate_sentence():
    from src.modules.assistant.tools.get_active_plan import render_plan
    nd = {"thuoc": [
        {"ten": "Prednisolone 5mg", "lieu": "8 viên", "cach_dung": "theo_lich", "gio": ["08:00"],
         "tu_ngay": "2026-12-10", "den_ngay": "2026-12-14"},
        {"ten": "Symbicort", "lieu": "2 nhát", "cach_dung": "theo_lich", "gio": ["08:00", "20:00"]},
    ]}
    lines = render_plan(nd).splitlines()
    assert "Thuốc Prednisolone 5mg được dùng 8 viên mỗi lần theo lịch lúc 08:00." in lines
    assert "Thuốc Prednisolone 5mg dùng từ ngày 10/12/2026 đến hết ngày 14/12/2026." in lines
    assert not any("Symbicort dùng" in x for x in lines)   # không có ngày thì không thêm câu
