from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.core.errors import Conflict, Forbidden, NotFound
from src.core.security import AuthContext, verify_password
from src.modules.identity import repository as repo
from src.modules.identity import service

ADMIN = AuthContext(user_id=uuid4(), role="quan_tri_vien")
FIELDS = dict(ten_dang_nhap="bs_moi", mat_khau="matkhau123", ten_hien_thi="BS Moi", vai_tro="bac_si")


@pytest.fixture
def users(monkeypatch):
    db = {}
    monkeypatch.setattr(repo, "get_user_by_username", lambda s, n: next((u for u in db.values() if u.ten_dang_nhap == n), None))
    monkeypatch.setattr(repo, "get_user", lambda s, ma: db.get(ma))

    def add(s, **kw):
        u = SimpleNamespace(ma=uuid4(), **kw)
        db[u.ma] = u
        return u
    monkeypatch.setattr(repo, "add_user", add)
    s = SimpleNamespace(flush=lambda: None)

    @contextmanager
    def scope(session):
        yield session or s
    monkeypatch.setattr(service, "_scope", scope)
    return db


def test_create_user_hashes_password(users):
    out = service.create_user(ADMIN, **FIELDS)
    u = users[out.ma]
    assert out.vai_tro == "bac_si" and out.quyen_bo_sung == [] and u.dang_hoat_dong
    assert u.mat_khau_bam != "matkhau123" and verify_password("matkhau123", u.mat_khau_bam)
    assert service.create_user(ADMIN, "bn_a", "pw", "BN A", "benh_nhan").vai_tro == "benh_nhan"    # theo vị trí


def test_create_user_rules(users):
    service.create_user(ADMIN, **FIELDS)
    with pytest.raises(Conflict):
        service.create_user(ADMIN, **FIELDS)
    with pytest.raises(service.Invalid):
        service.create_user(ADMIN, **{**FIELDS, "ten_dang_nhap": "x", "vai_tro": "root"})
    with pytest.raises(service.Invalid):
        service.create_user(ADMIN, ten_dang_nhap="x")
    for role in ("bac_si", "dieu_duong", "benh_nhan"):
        with pytest.raises(Forbidden):
            service.create_user(AuthContext(user_id=uuid4(), role=role), **{**FIELDS, "ten_dang_nhap": "y"})
    assert len(users) == 1


def test_grant_extra_permission(users):
    doc = service.create_user(ADMIN, **FIELDS)
    out = service.grant_extra_permission(ADMIN, doc.ma, "tiep_nhan")
    assert out.quyen_bo_sung == ["tiep_nhan"]
    assert service.grant_extra_permission(ADMIN, doc.ma, "tiep_nhan").quyen_bo_sung == ["tiep_nhan"]   # idempotent
    assert service.grant_extra_permission(ADMIN, doc.ma, "duyet_nguon").quyen_bo_sung == ["tiep_nhan", "duyet_nguon"]


def test_grant_extra_permission_rules(users):
    doc = service.create_user(ADMIN, **FIELDS)
    pat = service.create_user(ADMIN, "bn", "pw", "BN", "benh_nhan")
    with pytest.raises(Forbidden):
        service.grant_extra_permission(AuthContext(user_id=doc.ma, role="bac_si"), doc.ma, "tiep_nhan")
    with pytest.raises(service.Invalid):
        service.grant_extra_permission(ADMIN, doc.ma, "admin_all")
    with pytest.raises(service.Invalid):
        service.grant_extra_permission(ADMIN, pat.ma, "tiep_nhan")
    with pytest.raises(NotFound):
        service.grant_extra_permission(ADMIN, uuid4(), "tiep_nhan")
    assert users[doc.ma].quyen_bo_sung == []
