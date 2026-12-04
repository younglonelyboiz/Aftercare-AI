"""Đăng nhập, cookie phiên, /auth/me và get_ctx tra DB (Postgres thật)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.core.security import SESSION_COOKIE, encode_jwt
from tests.integration.conftest import DOT_AN, NURSE_HA, PATIENT_AN, USER_AN

pytestmark = pytest.mark.integration


@pytest.fixture
def client(session):
    from src.main import app
    return TestClient(app)


def _username(session, ma):
    return session.scalar(text("select ten_dang_nhap from users where ma = :m"), {"m": ma})


def test_login_sets_cookie_and_me_has_open_episode(client, session):
    r = client.post("/api/v1/auth/login", json={"username": _username(session, USER_AN), "password": "Demo@123"})
    assert r.status_code == 200, r.text
    assert SESSION_COOKIE in r.cookies
    assert r.json()["user"]["ma_dot"] == str(DOT_AN)
    me = client.get("/api/v1/auth/me")  # chỉ dùng cookie
    assert me.status_code == 200
    body = me.json()
    assert body["vai_tro"] == "benh_nhan" and body["patient_id"] == str(PATIENT_AN) and body["ma_dot"] == str(DOT_AN)


def test_wrong_password_rejected(client, session):
    r = client.post("/api/v1/auth/login", json={"ten_dang_nhap": _username(session, USER_AN), "mat_khau": "sai"})
    assert r.status_code == 403


def test_logout_clears_cookie(client, session):
    client.post("/api/v1/auth/login", json={"username": _username(session, USER_AN), "password": "Demo@123"})
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_get_ctx_uses_db_not_stale_token_claims(client, session):
    # token giả mạo/cũ: claims patient_id/ma_dot sai -> get_ctx lấy lại theo DB
    stale = encode_jwt({"sub": str(USER_AN), "role": "dieu_duong", "patient_id": str(NURSE_HA), "ma_dot": str(NURSE_HA)})
    body = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {stale}"}).json()
    assert body["vai_tro"] == "benh_nhan" and body["ma_dot"] == str(DOT_AN)


def test_deactivated_user_is_rejected(client, session):
    token = encode_jwt({"sub": str(USER_AN), "role": "benh_nhan"})
    session.execute(text("update users set dang_hoat_dong = false where ma = :m"), {"m": USER_AN})
    session.commit()
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_demo_accounts_and_demo_login(client):
    d = client.get("/api/v1/auth/demo-accounts").json()
    assert d["enabled"] and {a["vai_tro"] for a in d["accounts"]} >= {"benh_nhan", "dieu_duong"}
    assert all("mat_khau" not in a and "mat_khau_bam" not in a for a in d["accounts"])
    r = client.post("/api/v1/auth/demo-login", json={"user_id": str(NURSE_HA)})
    assert r.status_code == 200 and r.json()["user"]["vai_tro"] == "dieu_duong"
