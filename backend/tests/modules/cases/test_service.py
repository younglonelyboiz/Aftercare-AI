from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.core.errors import Conflict, Forbidden, NotFound
from src.core.security import AuthContext
from src.modules.cases import repository as repo
from src.modules.cases import service

PATIENT, DOC, DOT = uuid4(), uuid4(), uuid4()
EP = {"ma": DOT, "ma_benh_nhan": PATIENT, "ma_bac_si_phu_trach": DOC, "trang_thai": "dang_theo_doi"}


def ctx(role="benh_nhan", **kw):
    return AuthContext(user_id=kw.pop("user_id", uuid4()), role=role, **kw)


def mk_case(**kw):
    d = dict(ma=uuid4(), ma_dot=DOT, loai_viec="yeu_cau_lien_he", uu_tien="THUONG", trang_thai="CHO_NHAN",
             nguoi_xu_ly_id=None, huong_dan_tiep_theo=None, quyet_dinh_bac_si=None, ket_qua_dong=None,
             ma_sang_loc=None, ma_tin_nhan=None)
    d.update(kw)
    return SimpleNamespace(**d)


@pytest.fixture
def fake(monkeypatch):
    events, cases = [], {}
    monkeypatch.setattr(service.care_service, "get_episode_info", lambda s, ma: EP)
    monkeypatch.setattr(service, "record_event", lambda s, loai, **kw: events.append(loai))
    monkeypatch.setattr(repo, "get_by_key", lambda s, k: next((c for c in cases.values() if c.khoa_chuyen_ho_tro == k), None))

    def add(s, **kw):
        c = mk_case(ma=uuid4(), **kw)
        cases[c.ma] = c
        return c
    monkeypatch.setattr(repo, "add", add)
    monkeypatch.setattr(repo, "get", lambda s, ma: cases.get(ma))
    s = SimpleNamespace(flush=lambda: None, refresh=lambda c: None)
    return SimpleNamespace(events=events, cases=cases, s=s)


def test_open_case_patient_only(fake):
    out = service.open_case(ctx(patient_id=PATIENT, ma_dot=DOT), "yeu_cau_lien_he", "THUONG", "can goi lai", session=fake.s)
    assert out["trang_thai"] == "CHO_NHAN" and out["created"] is True and fake.events == ["MO_HO_SO"]
    again = service.open_case(ctx(patient_id=PATIENT, ma_dot=DOT, user_id=uuid4()), "yeu_cau_lien_he", "THUONG", "can goi lai", session=fake.s)
    assert again["created"] is False and len(fake.cases) == 1          # chống trùng khi retry
    with pytest.raises(Forbidden):
        service.open_case(ctx(patient_id=uuid4(), ma_dot=DOT), "canh_bao", "KHAN", "x", session=fake.s)
    with pytest.raises(NotFound):
        service.open_case(ctx(patient_id=PATIENT), "canh_bao", "KHAN", "x", session=fake.s)
    with pytest.raises(service.Invalid):
        service.open_case(ctx(patient_id=PATIENT, ma_dot=DOT), "bay_bay", "KHAN", "x", session=fake.s)


def test_claim_only_nurse_and_exclusive(fake, monkeypatch):
    c = mk_case()
    fake.cases[c.ma] = c
    with pytest.raises(Forbidden):
        service.claim_case(ctx("bac_si", user_id=DOC), c.ma, session=fake.s)
    monkeypatch.setattr(repo, "claim", lambda s, ma, u, at: False)       # người khác đã nhận trước
    with pytest.raises(Conflict):
        service.claim_case(ctx("dieu_duong"), c.ma, session=fake.s)


def test_close_requires_assigned_nurse_and_result(fake):
    nurse = ctx("dieu_duong")
    c = mk_case(trang_thai="DANG_XU_LY", nguoi_xu_ly_id=nurse.user_id)
    fake.cases[c.ma] = c
    with pytest.raises(Forbidden):
        service.close_case(ctx("dieu_duong"), c.ma, "xong", session=fake.s)
    with pytest.raises(service.Invalid):
        service.close_case(nurse, c.ma, "  ", session=fake.s)
    assert service.close_case(nurse, c.ma, "da lien he", session=fake.s)["trang_thai"] == "HOAN_TAT"


def test_doctor_decide_only_attending(fake):
    c = mk_case(trang_thai="CHO_BAC_SI", nguoi_xu_ly_id=uuid4())
    fake.cases[c.ma] = c
    with pytest.raises(Forbidden):
        service.doctor_decide(ctx("bac_si"), c.ma, "tang lieu", session=fake.s)
    with pytest.raises(Forbidden):
        service.doctor_decide(ctx("dieu_duong"), c.ma, "tang lieu", session=fake.s)
    out = service.doctor_decide(ctx("bac_si", user_id=DOC), c.ma, "tang lieu", session=fake.s)
    assert out["quyet_dinh_bac_si"] == "tang lieu" and out["trang_thai"] == "DANG_XU_LY"


def test_open_from_screening_idempotent(fake):
    sl = uuid4()
    a = service.open_from_screening(fake.s, ma_dot=DOT, ma_sang_loc=sl, loai_viec="canh_bao", uu_tien="KHAN", huong_dan="x")
    b = service.open_from_screening(fake.s, ma_dot=DOT, ma_sang_loc=sl, loai_viec="canh_bao", uu_tien="KHAN", huong_dan="x")
    assert a["created"] and not b["created"] and len(fake.cases) == 1


def test_list_requires_staff(fake):
    with pytest.raises(Forbidden):
        service.list_open_cases(ctx(patient_id=PATIENT), session=fake.s)


def test_cancel_case(fake):
    nurse, other = ctx("dieu_duong"), ctx("dieu_duong")
    waiting = mk_case(trang_thai="CHO_NHAN")
    fake.cases[waiting.ma] = waiting
    out = service.cancel_case(nurse, waiting.ma, "mo nham", session=fake.s)      # CHO_NHAN: điều dưỡng nào cũng hủy được
    assert out["trang_thai"] == "DA_HUY" and fake.events == ["HUY_HO_SO"] and waiting.dong_luc is not None
    with pytest.raises(Conflict):
        service.cancel_case(nurse, waiting.ma, "lai", session=fake.s)

    mine = mk_case(trang_thai="DANG_XU_LY", nguoi_xu_ly_id=nurse.user_id)
    fake.cases[mine.ma] = mine
    with pytest.raises(Forbidden):                       # đang có người xử lý: chỉ người đó
        service.cancel_case(other, mine.ma, "x", session=fake.s)
    assert service.cancel_case(nurse, mine.ma, "x", session=fake.s)["trang_thai"] == "DA_HUY"


def test_cancel_case_rules(fake):
    c = mk_case()
    fake.cases[c.ma] = c
    with pytest.raises(Forbidden):
        service.cancel_case(ctx("bac_si"), c.ma, "x", session=fake.s)
    with pytest.raises(service.Invalid):
        service.cancel_case(ctx("dieu_duong"), c.ma, "  ", session=fake.s)
    with pytest.raises(NotFound):
        service.cancel_case(ctx("dieu_duong"), uuid4(), "x", session=fake.s)
    assert c.trang_thai == "CHO_NHAN"


def test_close_open_for_episode(fake, monkeypatch):
    a, b = mk_case(trang_thai="CHO_NHAN"), mk_case(trang_thai="CHO_BAC_SI")
    monkeypatch.setattr(repo, "list_open_for_episode", lambda s, dot: [a, b])
    assert service.close_open_for_episode(fake.s, DOT, "het benh", uuid4()) == 2
    assert a.trang_thai == b.trang_thai == "HOAN_TAT" and "het benh" in a.ket_qua_dong and fake.events == ["DONG_HO_SO"] * 2


def test_list_open_cases_attaches_clinical_reason(fake, monkeypatch):
    sl, tn = uuid4(), uuid4()
    screen = mk_case(ma_sang_loc=sl, uu_tien="KHAN", huong_dan_tiep_theo="Dùng thuốc cắt cơn ngay")
    chat = mk_case(ma_tin_nhan=tn)
    manual = mk_case()
    monkeypatch.setattr(repo, "list_open", lambda s, *a, **k: [screen, chat, manual])
    monkeypatch.setattr(repo, "screening_reasons", lambda s, ids: {sl: {"ket_qua": "DO", "ly_do": {"quy_tac": [
        {"id": "R1", "ly_do": "PEF 45% chỉ số tốt nhất (< 60%)"}, {"id": "R2", "ly_do": "SpO2 91%"}]}}})
    monkeypatch.setattr(repo, "chat_sources", lambda s, ids: {tn: {"noi_dung": "em khó thở quá", "intent": "khan_cap"}})
    out = service.list_open_cases(ctx("dieu_duong"), session=fake.s)
    assert out[0]["ly_do_lam_sang"] == ["PEF 45% chỉ số tốt nhất (< 60%)", "SpO2 91%"]
    assert out[0]["ma_sang_loc"] == sl
    assert "em khó thở quá" in out[1]["ly_do_lam_sang"][0] and out[1]["ma_tin_nhan"] == tn
    assert out[2]["ly_do_lam_sang"] == []
