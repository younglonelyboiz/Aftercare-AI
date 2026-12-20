from datetime import date, datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
import yaml

from src.core.errors import Conflict, Forbidden, NotFound
from src.core.security import AuthContext
from src.modules.observation import repository as repo
from src.modules.observation import service
from src.modules.observation.schemas import FIELD_SPECS, DuLieu, normalize_chat
from src.modules.screening import engine

PATIENT, DOC, DOT = uuid4(), uuid4(), uuid4()
EP = {"ma": DOT, "ma_benh_nhan": PATIENT, "ma_bac_si_phu_trach": DOC, "trang_thai": "dang_theo_doi"}


def ctx(role="benh_nhan", **kw):
    return AuthContext(user_id=kw.pop("user_id", uuid4()), role=role, **kw)


@pytest.fixture
def fake(monkeypatch):
    stored = []
    monkeypatch.setattr(service.care_service, "get_episode_info", lambda s, ma: EP)
    monkeypatch.setattr(service.care_service, "get_active_plan_internal", lambda s, ma: None)
    monkeypatch.setattr(repo, "find_by_key", lambda s, u, k: next((o for o in stored if o.khoa_chong_trung == k), None))

    def add(s, **kw):
        o = SimpleNamespace(ma=uuid4(), tao_luc=datetime.now(timezone.utc), **kw)
        stored.append(o)
        return o
    monkeypatch.setattr(repo, "add_observation", add)
    monkeypatch.setattr(service.screening_service, "screen_observation",
                        lambda s, **kw: {"ket_qua": "DO", "kw": kw})
    return stored


def test_field_specs_match_yaml():
    yaml_fields = engine.load_rules()["fields"]
    assert set(FIELD_SPECS) == set(yaml_fields)
    for name, spec in FIELD_SPECS.items():
        y = yaml_fields[name]
        assert {"int": "int", "bool": "bool", "enum": "enum"}[spec[0]] == y["type"]
        if spec[0] == "int":
            assert (spec[1], spec[2]) == (y["min"], y["max"])
        if spec[0] == "enum":
            assert list(spec[1]) == y["values"]


def test_du_lieu_validation():
    ok = DuLieu(pef={"trang_thai": "co_du_lieu", "gia_tri": 310, "nguon": "benh_nhan_khai"},
                spo2={"trang_thai": "khong_co_thiet_bi"})
    assert ok.to_json()["spo2"] == {"trang_thai": "khong_co_thiet_bi"}
    for bad in ({"pef": {"trang_thai": "co_du_lieu", "gia_tri": 10, "nguon": "benh_nhan_khai"}},
                {"pef": {"trang_thai": "chua_do", "gia_tri": 0}},                    # chưa đo không được là 0
                {"ho": {"trang_thai": "co_du_lieu", "gia_tri": 1, "nguon": "ai_trich_xuat"}},
                {"khong_ton_tai": {"trang_thai": "chua_do"}}):
        with pytest.raises(Exception):
            DuLieu(**bad)


def test_normalize_chat_forces_ai_source():
    out = normalize_chat({"tim_moi": True, "pef": None, "ho": {"trang_thai": "co_du_lieu", "gia_tri": True, "nguon": "benh_nhan_khai"}})
    assert out["tim_moi"] == {"trang_thai": "co_du_lieu", "gia_tri": True, "nguon": "ai_trich_xuat"}
    assert out["pef"] == {"trang_thai": "chua_tra_loi"}
    assert out["ho"]["nguon"] == "ai_trich_xuat"


def test_submit_from_chat_stores_and_screens(fake):
    c = ctx(patient_id=PATIENT, ma_dot=DOT)
    out = service.submit_from_chat(c, {"tim_moi": True}, "moi toi tim", session=object())
    obs = fake[0]
    assert (obs.nguon, obs.loai, obs.loi_ke_goc, obs.nguoi_gui) == ("chat", "symptom", "moi toi tim", c.user_id)
    assert obs.du_lieu["tim_moi"]["nguon"] == "ai_trich_xuat"
    assert out["screening"]["ket_qua"] == "DO" and out["created"] is True
    again = service.submit_from_chat(c, {"tim_moi": True}, "moi toi tim", session=object())
    assert again["created"] is False and len(fake) == 1


def test_submit_from_chat_permissions(fake):
    with pytest.raises(NotFound):
        service.submit_from_chat(ctx(patient_id=PATIENT), {}, "x", session=object())          # không có ma_dot
    for bad in (ctx(patient_id=uuid4(), ma_dot=DOT), ctx("dieu_duong", ma_dot=DOT), ctx("bac_si", user_id=DOC, ma_dot=DOT)):
        with pytest.raises(Forbidden):
            service.submit_from_chat(bad, {"ho": True}, "x", session=object())
    assert fake == []


def test_closed_episode_rejected(fake, monkeypatch):
    monkeypatch.setattr(service.care_service, "get_episode_info", lambda s, ma: {**EP, "trang_thai": "da_ket_thuc"})
    with pytest.raises(Conflict):
        service.submit_from_chat(ctx(patient_id=PATIENT, ma_dot=DOT), {"ho": True}, "x", session=object())


def test_list_medication_logs_permissions(monkeypatch):
    monkeypatch.setattr(service.care_service, "get_episode_info", lambda s, ma: EP)
    log = SimpleNamespace(ma=uuid4(), ma_dot=DOT, med_key="s", cach_dung="theo_lich", ngay_du_kien=date(2026, 12, 4),
                          gio_du_kien="08:00", dung_thuc_te_luc=None, ma_observation=None)
    monkeypatch.setattr(repo, "list_logs", lambda s, d, n=None, tu=None, den=None: [log])
    for ok in (ctx(patient_id=PATIENT), ctx("dieu_duong"), ctx("bac_si", user_id=DOC)):
        assert service.list_medication_logs(ok, DOT, None, session=object())[0]["med_key"] == "s"
    for bad in (ctx(patient_id=uuid4()), ctx("bac_si"), ctx("quan_tri_vien")):
        with pytest.raises(Forbidden):
            service.list_medication_logs(bad, DOT, None, session=object())


# ---- correct_medication_log / submit_followup ----
def _log(**kw):
    d = dict(ma=uuid4(), ma_dot=DOT, med_key="s", cach_dung="theo_lich", ngay_du_kien=date(2026, 12, 4),
             gio_du_kien="08:00", dung_thuc_te_luc=datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc), ma_observation=None)
    d.update(kw)
    return SimpleNamespace(**d)


def test_correct_medication_log(monkeypatch):
    log, events = _log(), []
    monkeypatch.setattr(service.care_service, "get_episode_info", lambda s, ma: EP)
    monkeypatch.setattr(repo, "get_log", lambda s, ma: log if ma == log.ma else None)
    monkeypatch.setattr(service, "record_event", lambda s, loai, **kw: events.append((loai, kw)))
    s = SimpleNamespace(flush=lambda: None)
    new = datetime(2026, 12, 4, 2, 30, tzinfo=timezone.utc)
    out = service.correct_medication_log(ctx(patient_id=PATIENT), log.ma, new, session=s)
    assert out["dung_thuc_te_luc"] == new and log.dung_thuc_te_luc == new
    loai, kw = events[0]
    assert loai == "SUA_GHI_NHAN_THUOC" and kw["chi_tiet"]["dung_thuc_te_luc_cu"].startswith("2026-12-04T01:00")
    for bad in (ctx(patient_id=uuid4()), ctx("dieu_duong"), ctx("bac_si", user_id=DOC)):
        with pytest.raises(Forbidden):
            service.correct_medication_log(bad, log.ma, new, session=s)
    with pytest.raises(NotFound):
        service.correct_medication_log(ctx(patient_id=PATIENT), uuid4(), new, session=s)
    with pytest.raises(service.Invalid):                 # tương lai
        service.correct_medication_log(ctx(patient_id=PATIENT), log.ma, datetime(2099, 1, 1, tzinfo=timezone.utc), session=s)
    assert len(events) == 1


TIM = {"tim_moi": {"trang_thai": "co_du_lieu", "gia_tri": True, "nguon": "benh_nhan_khai"}}
HO = {"ho": {"trang_thai": "co_du_lieu", "gia_tri": True, "nguon": "benh_nhan_khai"}}


def test_submit_followup(fake, monkeypatch):
    prev = SimpleNamespace(ma=uuid4(), ma_dot=DOT, loai="symptom")
    monkeypatch.setattr(repo, "get_observation", lambda s, ma: prev if ma == prev.ma else None)
    c = ctx(patient_id=PATIENT)
    out = service.submit_followup(c, prev.ma, TIM, session=object())
    new = fake[0]
    assert new.ma_ban_truoc == prev.ma and new.nguon == "form" and new.khoa_chong_trung == f"followup:{prev.ma}"
    assert out["screening"]["ket_qua"] == "DO" and out["created"] is True
    again = service.submit_followup(c, prev.ma, TIM, session=object())
    assert again["created"] is False and len(fake) == 1                      # retry không tạo trùng
    with pytest.raises(Conflict):                                            # khác nội dung: không ghi đè
        service.submit_followup(c, prev.ma, HO, session=object())


def test_submit_followup_rules(fake, monkeypatch):
    prev = SimpleNamespace(ma=uuid4(), ma_dot=DOT, loai="symptom")
    checkin = SimpleNamespace(ma=uuid4(), ma_dot=DOT, loai="checkin")
    monkeypatch.setattr(repo, "get_observation", lambda s, ma: {prev.ma: prev, checkin.ma: checkin}.get(ma))
    with pytest.raises(NotFound):
        service.submit_followup(ctx(patient_id=PATIENT), uuid4(), {}, session=object())
    with pytest.raises(Forbidden):
        service.submit_followup(ctx(patient_id=uuid4()), prev.ma, HO, session=object())
    with pytest.raises(service.Invalid):
        service.submit_followup(ctx(patient_id=PATIENT), checkin.ma, HO, session=object())
    with pytest.raises(service.Invalid):
        service.submit_followup(ctx(patient_id=PATIENT), prev.ma, {"khong_co_truong": 1}, session=object())
    assert fake == []
