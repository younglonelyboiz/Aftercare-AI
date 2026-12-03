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
