"""API quản trị tài khoản trên Postgres thật."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.core.security import encode_jwt
from tests.integration.conftest import NURSE_HA, USER_AN

pytestmark = pytest.mark.integration

ADMIN = "00000000-0000-0000-0000-000000000401"


def _h(sub, role):
    return {"Authorization": f"Bearer {encode_jwt({'sub': sub, 'role': role})}"}


@pytest.fixture
def client(session):
    from src.main import app
    return TestClient(app)


def test_admin_lists_users_and_patients_but_not_clinical(client):
    users = client.get("/api/v1/admin/users", headers=_h(ADMIN, "quan_tri_vien")).json()
    assert any(u["patient_id"] for u in users if u["vai_tro"] == "benh_nhan")
    pats = client.get("/api/v1/admin/patients", headers=_h(ADMIN, "quan_tri_vien")).json()
    assert pats and set(pats[0]) == {"ma", "ma_benh_nhan", "ho_ten", "co_tai_khoan"}


def test_non_admin_forbidden(client):
    assert client.get("/api/v1/admin/users", headers=_h(str(NURSE_HA), "dieu_duong")).status_code == 403


def test_create_nurse_then_login(client):
    r = client.post("/api/v1/admin/users", headers=_h(ADMIN, "quan_tri_vien"),
                    json={"ten_dang_nhap": "dd_moi", "mat_khau": "MatKhau@123", "ten_hien_thi": "ĐD Mới",
                          "vai_tro": "dieu_duong"})
    assert r.status_code == 201, r.text
    assert client.post("/api/v1/auth/login", json={"username": "dd_moi", "password": "MatKhau@123"}).status_code == 200


def test_lock_user_takes_effect_immediately_and_no_self_lock(client):
    patient = _h(str(USER_AN), "benh_nhan")
    assert client.get("/api/v1/auth/me", headers=patient).status_code == 200
    r = client.patch(f"/api/v1/admin/users/{USER_AN}", headers=_h(ADMIN, "quan_tri_vien"), json={"dang_hoat_dong": False})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me", headers=patient).status_code == 401
    r = client.patch(f"/api/v1/admin/users/{ADMIN}", headers=_h(ADMIN, "quan_tri_vien"), json={"dang_hoat_dong": False})
    assert r.status_code == 422
