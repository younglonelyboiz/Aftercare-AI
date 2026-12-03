"""Ca kiểm thử tối thiểu của docs-rebuild/screening/README.md (21 ca) + vài ca biên."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.modules.screening import engine

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
PLAN = {"chi_so_nen": {"pef": 400}}


def v(x):
    return {"trang_thai": "co_du_lieu", "gia_tri": x, "nguon": "benh_nhan_khai"}


def missing(state="chua_do"):
    return {"trang_thai": state}


def normal(**extra):
    d = {"kho_tho": v("khong"), "ho": v(False), "kho_khe": v(False), "tuc_nguc": v(False),
         "thuc_giac_dem": v(False), "trieu_chung_sang": v(False), "hoat_dong": v("binh_thuong")}
    d.update(extra)
    return d


SYMPTOMS = ["kho_tho", "ho", "kho_khe", "tuc_nguc", "thuc_giac_dem", "trieu_chung_sang", "hoat_dong"]

CASES = [
    # (id, du_lieu, plan, history, ket_qua, rule)
    (1, {"pef": v(220)}, PLAN, [], "DO", "R05_pef_duoi_nguong_do"),
    (2, normal(pef=v(280)), PLAN, [], "VANG", "R10_pef_vang"),
    (3, normal(pef=v(320)), PLAN, [], "XANH", None),
    (4, {"spo2": v(89)}, PLAN, [], "DO", "R04_spo2_duoi_nguong_do"),
    (5, normal(spo2=v(92), pef=v(380)), PLAN, [], "VANG", "R11_spo2_vang"),
    (6, normal(spo2=v(95), pef=v(380)), PLAN, [], "XANH", None),
    (7, {"tim_moi": v(True)}, PLAN, [], "DO", "R02_tim_moi"),
    (8, {"cat_con_khong_do": v(True), "pef": missing()}, PLAN, [], "DO", "R06_cat_con_khong_do"),
    (9, {"kho_tho": v("khi_nghi")}, PLAN, [], "DO", "R07_kho_tho_khi_nghi"),
    (10, normal(thuc_giac_dem=v(True), pef=v(380)), PLAN, [], "VANG", "R13_trieu_chung_dem_sang"),
    (11, normal(so_nhat_cat_con=v(8), pef=v(380)), PLAN, [], "XANH", None),
    (12, normal(so_ngay_cat_con_7n=v(3), pef=v(380)), PLAN, [], "VANG", "R16_kiem_soat_kem_7n"),
    (13, {"pef": missing(), **{k: missing("chua_tra_loi") for k in SYMPTOMS}}, PLAN, [],
     "CHUA_DU_DU_LIEU", None),
    (14, normal(pef=v(300)), {}, [], "XANH", None),
    (15, {k: x for k, x in normal(pef=v(300)).items() if k != "hoat_dong"}, {}, [],
     "CHUA_DU_DU_LIEU", None),
    (16, normal(kho_khe=v(True)), PLAN, [("VANG", NOW - timedelta(hours=26))], "DO",
     "R09_vang_keo_dai_24h"),
    (17, normal(pef=v(260)), {**PLAN, "nguong": {"pef_do_pct": 70}}, [], "DO", "R05_pef_duoi_nguong_do"),
    (19, {"nang_len_nhanh": v(True)}, PLAN, [], "DO", "R17_nang_len_nhanh"),
    (20, normal(can_cat_con_lai_3h=v(True), pef=v(380)), PLAN, [], "DO", "R15_cat_con_lai_3h"),
    (21, normal(trieu_chung_sang=v(True), pef=v(380)), PLAN, [], "VANG", "R13_trieu_chung_dem_sang"),
]


@pytest.mark.parametrize("n,du_lieu,plan,history,expected,rule", CASES, ids=[f"case{c[0]}" for c in CASES])
def test_readme_cases(n, du_lieu, plan, history, expected, rule):
    out = engine.evaluate(du_lieu, plan, history, now=NOW)
    assert out.ket_qua == expected
    if rule:
        assert rule in out.rule_ids
    if expected in ("XANH", "CHUA_DU_DU_LIEU"):
        assert out.rule_ids == []


def test_case18_override_out_of_range_ignored_with_warning():
    plan = {**PLAN, "nguong": {"spo2_do": 80}}
    out = engine.evaluate({"spo2": v(85)}, plan, now=NOW)
    assert out.params["spo2_do"] == 90
    assert out.ket_qua == "DO"                      # 85 < 90 (mặc định), không phải 85 >= 80
    assert any("spo2_do" in w for w in out.warnings)


def test_vang_24h_not_triggered_after_green_or_under_24h():
    du = normal(kho_khe=v(True))
    young = engine.evaluate(du, PLAN, [("VANG", NOW - timedelta(hours=10))], now=NOW)
    assert young.ket_qua == "VANG"
    reset = engine.evaluate(du, PLAN, [("VANG", NOW - timedelta(hours=30)),
                                       ("XANH", NOW - timedelta(hours=5))], now=NOW)
    assert reset.ket_qua == "VANG"


def test_vang_24h_requires_current_vang():
    out = engine.evaluate(normal(pef=v(380)), PLAN, [("VANG", NOW - timedelta(hours=30))], now=NOW)
    assert out.ket_qua == "XANH"


def test_missing_is_not_normal():
    # pef chưa đo + không có triệu chứng -> không được coi là XANH
    assert engine.evaluate({"pef": missing(), "spo2": missing("khong_co_thiet_bi")}, PLAN, now=NOW).ket_qua == "CHUA_DU_DU_LIEU"


def test_no_baseline_skips_pef_rules():
    out = engine.evaluate(normal(pef=v(100)), {}, now=NOW)
    assert out.ket_qua == "XANH"


def test_guidance_fills_plan_text():
    plan = {"thuoc": [{"cach_dung": "khi_can", "ten": "Salbutamol"}],
            "huong_dan_hanh_dong": {"do": "xit 4 nhat"}}
    g = engine.guidance("DO", plan)
    assert "Salbutamol" in g["cac_buoc"][0] and "xit 4 nhat" in g["cac_buoc"][0]
    assert g["mo_ho_so"] == {"loai_viec": "canh_bao", "uu_tien": "KHAN"}
    assert engine.guidance("XANH")["mo_ho_so"] is None
