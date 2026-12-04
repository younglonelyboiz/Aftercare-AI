from types import SimpleNamespace
from uuid import uuid4

from src.modules.screening import repository as repo
from src.modules.screening import service

DOT, OBS = uuid4(), uuid4()


def v(x):
    return {"trang_thai": "co_du_lieu", "gia_tri": x, "nguon": "ai_trich_xuat"}


def setup(monkeypatch, plan=None):
    rows, opened = [], []
    monkeypatch.setattr(service.care_service, "get_active_plan_internal",
                        lambda s, d: {"noi_dung": plan} if plan else None)
    monkeypatch.setattr(repo, "get_latest_for_observation", lambda s, o: rows[-1] if rows else None)
    monkeypatch.setattr(repo, "history_for_episode", lambda s, d, exclude_observation=None: [])
    monkeypatch.setattr(repo, "next_round", lambda s, o: 0)

    def add(s, **kw):
        r = SimpleNamespace(ma=uuid4(), **kw)
        rows.append(r)
        return r
    monkeypatch.setattr(repo, "add_result", add)
    monkeypatch.setattr(service.cases_service, "open_from_screening", lambda s, **kw: opened.append(kw))
    return rows, opened


def test_red_opens_urgent_case_once(monkeypatch):
    rows, opened = setup(monkeypatch)
    out = service.screen_observation(None, ma_observation=OBS, ma_dot=DOT, ma_ke_hoach=None, du_lieu={"tim_moi": v(True)})
    assert out["ket_qua"] == "DO" and out["rule_ids"] == ["R02_tim_moi"] and out["huong_dan_khan"]
    assert opened[0]["uu_tien"] == "KHAN" and opened[0]["loai_viec"] == "canh_bao"
    service.screen_observation(None, ma_observation=OBS, ma_dot=DOT, ma_ke_hoach=None, du_lieu={"tim_moi": v(True)})
    assert len(rows) == 1 and len(opened) == 1


def test_green_and_insufficient_open_nothing(monkeypatch):
    rows, opened = setup(monkeypatch)
    out = service.screen_observation(None, ma_observation=OBS, ma_dot=DOT, ma_ke_hoach=None, du_lieu={})
    assert out["ket_qua"] == "CHUA_DU_DU_LIEU" and opened == [] and rows[0].huong_dan_khan is None


def test_plan_threshold_override_used(monkeypatch):
    plan = {"chi_so_nen": {"pef": 400}, "nguong": {"pef_do_pct": 70}}
    setup(monkeypatch, plan)
    out = service.screen_observation(None, ma_observation=OBS, ma_dot=DOT, ma_ke_hoach=None, du_lieu={"pef": v(260)})
    assert out["ket_qua"] == "DO"


# ---- rescreen ----
import pytest  # noqa: E402

from src.core.errors import Forbidden, NotFound  # noqa: E402
from src.core.security import AuthContext  # noqa: E402

DOC = uuid4()


def _setup_rescreen(monkeypatch, prev_ket_qua, du_lieu):
    rows, opened = setup(monkeypatch)
    prev = SimpleNamespace(ma=uuid4(), ket_qua=prev_ket_qua)
    monkeypatch.setattr(repo, "get_latest_for_observation", lambda s, o: prev if o == OBS else None)
    monkeypatch.setattr(repo, "observation_scope",
                        lambda s, o: {"ma": OBS, "ma_dot": DOT, "ma_ke_hoach": None, "du_lieu": du_lieu} if o == OBS else None)
    monkeypatch.setattr(repo, "next_round", lambda s, o: 1)
    monkeypatch.setattr(service.care_service, "get_episode_info",
                        lambda s, d: {"ma": DOT, "ma_benh_nhan": uuid4(), "ma_bac_si_phu_trach": DOC})
    return rows, opened


def test_rescreen_adds_round_and_opens_case_when_changed(monkeypatch):
    rows, opened = _setup_rescreen(monkeypatch, "XANH", {"tim_moi": v(True)})
    out = service.rescreen(AuthContext(user_id=uuid4(), role="dieu_duong"), OBS, session=None)
    assert out["ket_qua"] == "DO" and rows[0].lan_danh_gia == 1 and len(opened) == 1


def test_rescreen_same_result_opens_no_new_case(monkeypatch):
    rows, opened = _setup_rescreen(monkeypatch, "DO", {"tim_moi": v(True)})
    service.rescreen(AuthContext(user_id=DOC, role="bac_si"), OBS, session=None)
    assert len(rows) == 1 and opened == []


def test_rescreen_permissions(monkeypatch):
    rows, _ = _setup_rescreen(monkeypatch, "XANH", {"tim_moi": v(True)})
    for bad in (AuthContext(user_id=uuid4(), role="benh_nhan"), AuthContext(user_id=uuid4(), role="bac_si"),
                AuthContext(user_id=uuid4(), role="quan_tri_vien")):
        with pytest.raises(Forbidden):
            service.rescreen(bad, OBS, session=None)
    with pytest.raises(NotFound):
        service.rescreen(AuthContext(user_id=uuid4(), role="dieu_duong"), uuid4(), session=None)
    assert rows == []
