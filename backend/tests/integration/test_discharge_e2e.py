"""E2E xuất viện: bác sĩ chốt kế hoạch -> bệnh nhân đăng nhập -> check-in -> sàng lọc theo ngưỡng bác sĩ
-> điều dưỡng thấy hồ sơ. Chạy trên Postgres thật (aftercare_rebuild_test)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.core.security import encode_jwt
from tests.integration.conftest import DOCTOR_HUY, NURSE_HA, PATIENT_AN

pytestmark = pytest.mark.integration

PLAN = {
    "chi_so_nen": {"pef": 400, "spo2": 97},
    "thuoc": [
        {"med_key": "symbicort", "ten": "Symbicort 160/4.5", "lieu": "2 nhát", "cach_dung": "theo_lich", "gio": ["08:00", "20:00"]},
        {"med_key": "ventolin", "ten": "Ventolin 100mcg", "lieu": "2 nhát", "cach_dung": "khi_can",
         "dieu_kien": "Khi khó thở"},
    ],
    "theo_doi": {"gio": "19:00"},
    "nguong": {"pef_do_pct": 50, "pef_vang_pct": 80},
    "huong_dan_hanh_dong": {"xanh": "Tiếp tục thuốc.", "vang": "Xịt Ventolin 2 nhát, theo dõi 20 phút.",
                            "do": "Xịt Ventolin 4 nhát và gọi 115."},
}


def _h(sub, role, extra=()):
    return {"Authorization": f"Bearer {encode_jwt({'sub': str(sub), 'role': role, 'quyen_bo_sung': list(extra)})}"}


@pytest.fixture
def client(session):
    from src.main import app
    return TestClient(app)


def _discharge_new(client, **over):
    body = {"benh_nhan_moi": {"ma_benh_nhan": "BN-E2E-01", "ho_ten": "Lê Văn Test", "ngay_sinh": "1980-05-01"},
            "ket_thuc_du_kien": (date.today() + timedelta(days=30)).isoformat(),
            "noi_dung": PLAN, "ten_dang_nhap": "bn_e2e", **over}
    return client.post("/api/v1/discharge", headers=_h(DOCTOR_HUY, "bac_si"), json=body)


def test_full_flow_doctor_to_patient_to_nurse(client, session):
    r = _discharge_new(client)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["episode"]["trang_thai"] == "dang_theo_doi" and out["plan"]["trang_thai"] == "da_duyet"
    assert out["plan"]["noi_dung"]["chi_so_nen"]["nguon"] == "giay_ra_vien"
    pw = out["tai_khoan"]["mat_khau_tam"]

    # bệnh nhân đăng nhập bằng mật khẩu tạm -> đợt đang mở có ngay
    pc = TestClient(client.app)
    me = pc.post("/api/v1/auth/login", json={"username": "bn_e2e", "password": pw}).json()["user"]
    ma_dot = out["episode"]["ma"]
    assert me["ma_dot"] == ma_dot
    plan = pc.get(f"/api/v1/episodes/{ma_dot}/plan").json()
    assert plan["noi_dung"]["nguong"]["pef_do_pct"] == 50

    # PEF 180/400 = 45% < ngưỡng đỏ 50% của bác sĩ -> DO, mở hồ sơ cho điều dưỡng
    ck = pc.post(f"/api/v1/episodes/{ma_dot}/checkins",
                 json={"du_lieu": {"pef": {"trang_thai": "co_du_lieu", "gia_tri": 180, "nguon": "benh_nhan_khai"}}, "ngay_lich": date.today().isoformat(), "khoa_chong_trung": "e2e-1"})
    assert ck.status_code in (200, 201), ck.text
    assert ck.json()["screening"]["ket_qua"] == "DO"
    cases = client.get("/api/v1/cases", headers=_h(NURSE_HA, "dieu_duong")).json()
    assert any(c["ma_dot"] == ma_dot for c in cases)

    # bác sĩ thấy đợt mình phụ trách
    mine = client.get("/api/v1/my-episodes", headers=_h(DOCTOR_HUY, "bac_si")).json()
    assert any(e["ma"] == ma_dot and e["benh_nhan"]["ho_ten"] == "Lê Văn Test" for e in mine)


def test_only_doctor_and_validation(client, session):
    assert _discharge_new(client).status_code == 201
    r = client.post("/api/v1/discharge", headers=_h(NURSE_HA, "dieu_duong"),
                    json={"benh_nhan_moi": {"ma_benh_nhan": "X", "ho_ten": "X"}, "noi_dung": PLAN})
    assert r.status_code == 403
    no_reliever = {**PLAN, "thuoc": PLAN["thuoc"][:1]}
    r = _discharge_new(client, benh_nhan_moi={"ma_benh_nhan": "BN-E2E-02", "ho_ten": "Y"}, noi_dung=no_reliever,
                       ten_dang_nhap="bn_e2e2")
    assert r.status_code == 422
    # giao dịch rollback: hồ sơ BN-E2E-02 không bị tạo dở
    session.rollback()
    assert session.scalar(text("select count(*) from patients where ma_benh_nhan='BN-E2E-02'")) == 0


def test_existing_patient_with_open_episode_conflicts(client):
    r = client.post("/api/v1/discharge", headers=_h(DOCTOR_HUY, "bac_si"),
                    json={"ma_benh_nhan": str(PATIENT_AN), "noi_dung": PLAN})
    assert r.status_code == 409
