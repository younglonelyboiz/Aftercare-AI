"""Cổng duyệt / rollback / sửa nội dung ở tầng service, với repository giả (không cần Postgres).

Luồng đầy đủ trên Postgres thật: tests/integration/test_knowledge_upload.py.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.core.errors import Forbidden
from src.modules.knowledge import repository, service

ADMIN = SimpleNamespace(role="quan_tri_vien", user_id=uuid4())
NURSE = SimpleNamespace(role="dieu_duong", user_id=uuid4())


def _doc(nhan, trang_thai="NHAP", xu_ly="XONG", duyet_luc=None):
    return SimpleNamespace(ma=uuid4(), khoa_tai_lieu="k", nhan_phien_ban=nhan, ten_tai_lieu="T", ten_file=None,
                           trang_thai=trang_thai, trang_thai_xu_ly=xu_ly, loi_xu_ly=None, so_chunk=1,
                           tao_luc=None, duyet_luc=duyet_luc, nguoi_duyet=None, phien_duyet=0, dia_chi_nguon="x")


@pytest.fixture
def repo(monkeypatch):
    state = {"docs": [], "problems": {}, "chunks": {}, "chunk_doc": {}, "relinked": []}

    def set_status(s, ma, tt):
        d = next(d for d in state["docs"] if d.ma == ma)
        d.trang_thai, d.phien_duyet = tt, d.phien_duyet + 1
        return d

    monkeypatch.setattr(repository, "get_document", lambda s, ma: next((d for d in state["docs"] if d.ma == ma), None))
    monkeypatch.setattr(repository, "versions_of", lambda s, k: [d for d in state["docs"] if d.khoa_tai_lieu == k])
    monkeypatch.setattr(repository, "set_status", set_status)
    monkeypatch.setattr(repository, "index_problems", lambda s, ma: state["problems"].get(ma, []))
    monkeypatch.setattr(repository, "get_chunk", lambda s, cid: state["chunks"].get(cid))
    monkeypatch.setattr(repository, "document_of_chunk", lambda s, cid: state["chunk_doc"].get(cid))
    monkeypatch.setattr(repository, "relink_chunk", lambda s, cid, c: state["relinked"].append((cid, c)))
    return state


def test_process_upload_leaves_draft_pending(repo, monkeypatch):
    old = _doc("v1", "DA_DUYET")
    new = _doc("v2", "NHAP", "DANG_XU_LY")
    repo["docs"] += [old, new]
    monkeypatch.setenv("KNOWLEDGE_D2Q", "0")
    monkeypatch.setattr(repository, "insert_chunks", lambda s, ma, rows: None)

    class S:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def commit(self): pass
        def rollback(self): pass
    monkeypatch.setattr(service, "_scope", lambda s: S())
    service.process_upload(new.ma, embed_batch=lambda t: [], to_rows=lambda *a: [{"chunk_id": "c"}])
    assert (new.trang_thai, new.trang_thai_xu_ly) == ("NHAP", "XONG")
    assert old.trang_thai == "DA_DUYET"   # bản cũ vẫn phục vụ tới khi duyệt bản mới


def test_approve_switches_versions_and_records_approver(repo):
    old, new = _doc("v1", "DA_DUYET"), _doc("v2")
    repo["docs"] += [old, new]
    out = service.approve_document(ADMIN, None, new.ma)
    assert out["trang_thai"] == "DA_DUYET" and old.trang_thai == "HET_HIEU_LUC"
    assert new.nguoi_duyet == ADMIN.user_id and new.duyet_luc is not None


def test_approve_requires_admin(repo):
    d = _doc("v1")
    repo["docs"].append(d)
    with pytest.raises(Forbidden):
        service.approve_document(NURSE, None, d.ma)
    assert d.trang_thai == "NHAP"


def test_approve_refuses_incomplete_index_and_keeps_old(repo):
    old, new = _doc("v1", "DA_DUYET"), _doc("v2")
    repo["docs"] += [old, new]
    repo["problems"][new.ma] = ["c1 thiếu vector"]
    with pytest.raises(service.Invalid, match="thiếu vector"):
        service.approve_document(ADMIN, None, new.ma)
    assert old.trang_thai == "DA_DUYET" and new.trang_thai == "NHAP"


def test_approve_refuses_unfinished_processing(repo):
    d = _doc("v1", xu_ly="LOI")
    repo["docs"].append(d)
    with pytest.raises(service.Invalid):
        service.approve_document(ADMIN, None, d.ma)


def test_rollback_restores_most_recent_replaced_version(repo):
    now = datetime.now(timezone.utc)
    v1 = _doc("v1", "HET_HIEU_LUC", duyet_luc=now - timedelta(days=2))
    v2 = _doc("v2", "HET_HIEU_LUC", duyet_luc=now - timedelta(days=1))
    v3 = _doc("v3", "DA_DUYET", duyet_luc=now)
    draft = _doc("v4")  # chưa từng duyệt: không phải đích rollback
    repo["docs"] += [v1, v2, v3, draft]
    out = service.rollback_document(ADMIN, None, "k")
    assert out["nhan_phien_ban"] == "v2"
    assert (v2.trang_thai, v3.trang_thai, draft.trang_thai) == ("DA_DUYET", "HET_HIEU_LUC", "NHAP")


def test_rollback_without_history_fails(repo):
    repo["docs"].append(_doc("v1", "DA_DUYET", duyet_luc=datetime.now(timezone.utc)))
    with pytest.raises(service.Invalid):
        service.rollback_document(ADMIN, None, "k")


def test_edit_content_reembeds_and_relinks_draft(repo):
    d = _doc("v1")
    c = SimpleNamespace(chunk_id="c1", content="cũ", embedding=[0.0], char_count=2, meta={})
    repo["chunks"]["c1"], repo["chunk_doc"]["c1"] = c, d
    service.edit_chunk_content(ADMIN, None, "c1", "  mới  ", embed_text=lambda t: [1.0, 2.0])
    assert (c.content, c.embedding, c.char_count) == ("mới", [1.0, 2.0], 3)
    assert c.meta["noi_dung_sua_tay"] and repo["relinked"] == [("c1", "mới")]


def test_edit_content_refused_on_active_version(repo):
    d = _doc("v1", "DA_DUYET")
    repo["chunks"]["c1"] = SimpleNamespace(chunk_id="c1", content="cũ", embedding=[0.0], char_count=2, meta={})
    repo["chunk_doc"]["c1"] = d
    with pytest.raises(service.Invalid):
        service.edit_chunk_content(ADMIN, None, "c1", "mới", embed_text=lambda t: [1.0])


def test_edit_content_rejects_empty(repo):
    with pytest.raises(service.Invalid):
        service.edit_chunk_content(ADMIN, None, "c1", "   ", embed_text=lambda t: [1.0])


def test_document_pdf_source_covers_pending_version_admin_only(repo, monkeypatch):
    """Admin mở được PDF của đúng phiên bản, kể cả bản chờ duyệt; vai trò khác thì không."""
    old, new = _doc("v1", "DA_DUYET"), _doc("v2")
    old.dia_chi_nguon, new.dia_chi_nguon = "/kho/v1.pdf", "/kho/v2.pdf"
    repo["docs"] += [old, new]
    monkeypatch.setattr(repository, "document_chunks", lambda s, ma: [SimpleNamespace(document_tag="k")])
    assert service.document_pdf_source(ADMIN, None, new.ma) == ("/kho/v2.pdf", "k")
    with pytest.raises(Forbidden):
        service.document_pdf_source(NURSE, None, new.ma)
