"""Admin tải PDF -> vector -> phiên bản -> ẩn/hiện, trên Postgres thật (Docling và bge-m3 thay bằng hàm giả)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.core.security import encode_jwt
from tests.integration.conftest import NURSE_HA

pytestmark = pytest.mark.integration

ADMIN = "00000000-0000-0000-0000-000000000401"
PDF = b"%PDF-1.4 gia lap"


def _h(sub=ADMIN, role="quan_tri_vien"):
    return {"Authorization": f"Bearer {encode_jwt({'sub': sub, 'role': role})}"}


class _FakeEmbedder:
    def embed_batch(self, texts, batch_size=4):
        return [[0.01] * 1024 for _ in texts]

    def embed_text(self, text):
        return [0.02] * 1024


@pytest.fixture
def client(session, monkeypatch, tmp_path):
    from src.modules.knowledge import embedder, service
    from src.modules.knowledge.ingest import pipeline
    from src.modules.knowledge.ingest.extract import RawChunk

    def fake_rows(path, ma, khoa, ten, nhan, embed_batch, critical_pages, warning_pages):
        raw = [RawChunk(f"Bản {nhan}: gọi cấp cứu 115 khi lơ mơ, ngực im lặng, không nói được.", "Cấp cứu", 3, False),
               RawChunk(f"Bản {nhan}: súc miệng sau khi hít ICS để tránh nấm miệng, khàn tiếng.", "Kỹ thuật hít", 5, False)]
        return pipeline.build_rows(raw, ma, khoa, ten, nhan, embed_batch, critical_pages, warning_pages)

    monkeypatch.setattr(pipeline, "pdf_to_rows", fake_rows)
    monkeypatch.setattr(embedder, "BGEM3Embedder", _FakeEmbedder)
    monkeypatch.setattr(service, "STORAGE_DIR", tmp_path)
    monkeypatch.setenv("KNOWLEDGE_D2Q", "0")   # không gọi LLM thật trong test
    monkeypatch.setattr(service, "_retriever", None)
    from src.main import app
    yield TestClient(app)
    # medical_knowledge_chunks không bị conftest TRUNCATE: tự dọn chunk do test tạo.
    session.rollback()
    session.execute(text("delete from knowledge_chunk_links where chunk_id in "
                         "(select chunk_id from medical_knowledge_chunks where document_tag = 'test_upload')"))
    session.execute(text("delete from medical_knowledge_chunks where document_tag = 'test_upload'"))
    session.commit()


def _upload(client, nhan, khoa="test upload", ten="Tài liệu thử"):
    return client.post("/api/v1/admin/knowledge/documents", headers=_h(),
                       data={"khoa_tai_lieu": khoa, "nhan_phien_ban": nhan, "ten_tai_lieu": ten,
                             "trang_cap_cuu": "2-3"},
                       files={"file": ("thu.pdf", PDF, "application/pdf")})


def _docs(client):
    return {d["nhan_phien_ban"]: d for d in client.get("/api/v1/admin/knowledge/documents", headers=_h()).json()
            if d["khoa_tai_lieu"] == "test upload"}


def _approve(client, d):
    return client.post(f"/api/v1/admin/knowledge/documents/{d['ma']}/approve", headers=_h())


def _chunks(client, d):
    return client.get(f"/api/v1/admin/knowledge/documents/{d['ma']}/chunks", headers=_h()).json()


def test_upload_waits_for_approval_then_searchable(client):
    from src.modules.knowledge import service
    r = _upload(client, "v1")
    assert r.status_code == 202, r.text
    assert r.json()["trang_thai_xu_ly"] == "DANG_XU_LY"
    d = _docs(client)["v1"]           # TestClient chạy background task xong trước khi trả
    assert (d["trang_thai"], d["trang_thai_xu_ly"], d["so_chunk"]) == ("NHAP", "XONG", 2)
    chunks = _chunks(client, d)
    ids = {c["chunk_id"] for c in chunks}
    assert {c["knowledge_store"] for c in chunks} == {"KHO_1_CANH_BAO_CO_DO_CAP_CUU", "KHO_2_CHAM_SOC_HOI_PHUC_THEO_DOI"}
    assert not (ids & service.approved_chunk_ids())          # chưa duyệt: không tìm thấy

    r = _approve(client, d)
    assert r.status_code == 200 and r.json()["trang_thai"] == "DA_DUYET"
    assert ids <= service.approved_chunk_ids()                # đã duyệt: tìm thấy


def test_non_admin_cannot_approve(client):
    _upload(client, "v1")
    d = _docs(client)["v1"]
    r = client.post(f"/api/v1/admin/knowledge/documents/{d['ma']}/approve", headers=_h(str(NURSE_HA), "dieu_duong"))
    assert r.status_code == 403
    assert _docs(client)["v1"]["trang_thai"] == "NHAP"


def test_new_version_keeps_old_until_approved_and_rollback(client):
    from src.modules.knowledge import service
    _upload(client, "v1")
    _approve(client, _docs(client)["v1"])
    _upload(client, "v2", ten="")     # bỏ trống tên: giữ tên hiển thị của bản trước
    docs = _docs(client)
    v1_ids = {c["chunk_id"] for c in _chunks(client, docs["v1"])}
    v2_ids = {c["chunk_id"] for c in _chunks(client, docs["v2"])}
    assert docs["v1"]["trang_thai"] == "DA_DUYET" and docs["v2"]["trang_thai"] == "NHAP"
    assert docs["v2"]["ten_tai_lieu"] == "Tài liệu thử"
    assert v1_ids <= service.approved_chunk_ids() and not (v2_ids & service.approved_chunk_ids())

    _approve(client, docs["v2"])
    docs = _docs(client)
    assert docs["v1"]["trang_thai"] == "HET_HIEU_LUC" and docs["v2"]["trang_thai"] == "DA_DUYET"
    approved = service.approved_chunk_ids()
    assert v2_ids <= approved and not (v1_ids & approved)     # không trộn hai phiên bản

    r = client.post("/api/v1/admin/knowledge/rollback", headers=_h(), json={"khoa_tai_lieu": "test upload"})
    assert r.status_code == 200 and r.json()["nhan_phien_ban"] == "v1"
    docs = _docs(client)
    assert docs["v1"]["trang_thai"] == "DA_DUYET" and docs["v2"]["trang_thai"] == "HET_HIEU_LUC"
    approved = service.approved_chunk_ids()
    assert v1_ids <= approved and not (v2_ids & approved)

    r = client.patch(f"/api/v1/admin/knowledge/documents/{docs['v1']['ma']}", headers=_h(), json={"hien": False})
    assert r.json()["trang_thai"] == "THU_HOI"


def test_failed_new_version_keeps_old_serving(client, monkeypatch):
    from src.modules.knowledge import service
    from src.modules.knowledge.ingest import pipeline
    _upload(client, "v1")
    _approve(client, _docs(client)["v1"])
    v1_ids = {c["chunk_id"] for c in _chunks(client, _docs(client)["v1"])}

    def boom(*a, **k):
        raise ValueError("hỏng")
    monkeypatch.setattr(pipeline, "pdf_to_rows", boom)
    _upload(client, "v2")
    docs = _docs(client)
    assert docs["v2"]["trang_thai_xu_ly"] == "LOI" and docs["v1"]["trang_thai"] == "DA_DUYET"
    assert v1_ids <= service.approved_chunk_ids()
    assert _approve(client, docs["v2"]).status_code == 422


def test_edit_content_reembeds_and_relinks_before_approval(client, session):
    from src.modules.knowledge import service
    _upload(client, "v1")
    d = _docs(client)["v1"]
    cid = _chunks(client, d)[0]["chunk_id"]
    new = "Nội dung đã sửa: gọi 115 ngay khi tím tái."
    r = client.put(f"/api/v1/admin/knowledge/chunks/{cid}/content", headers=_h(), json={"content": new})
    assert r.status_code == 200, r.text
    chunk = next(c for c in _chunks(client, d) if c["chunk_id"] == cid)
    assert chunk["content"] == new and chunk["noi_dung_sua_tay"]
    assert _approve(client, d).status_code == 200               # mã băm liên kết đã cập nhật -> index hợp lệ
    assert cid in service.approved_chunk_ids()
    # bản đang hiện: không sửa trực tiếp
    r = client.put(f"/api/v1/admin/knowledge/chunks/{cid}/content", headers=_h(), json={"content": "khác"})
    assert r.status_code == 422


def test_approve_refuses_incomplete_index(client, session):
    _upload(client, "v1")
    d = _docs(client)["v1"]
    cid = _chunks(client, d)[0]["chunk_id"]
    session.execute(text("update medical_knowledge_chunks set embedding = null where chunk_id = :c"), {"c": cid})
    session.commit()
    r = _approve(client, d)
    assert r.status_code == 422 and "thiếu vector" in r.json()["detail"]
    assert _docs(client)["v1"]["trang_thai"] == "NHAP"


def test_relabel_and_delete(client):
    _upload(client, "v1")
    _upload(client, "v2")
    _approve(client, _docs(client)["v2"])
    docs = _docs(client)
    cid = _chunks(client, docs["v2"])[1]["chunk_id"]
    r = client.patch(f"/api/v1/admin/knowledge/chunks/{cid}", headers=_h(),
                     json={"knowledge_store": "KHO_1_CANH_BAO_CO_DO_CAP_CUU", "safety_tier": "HIGH_RISK_WARNING"})
    assert r.status_code == 200
    chunk = next(c for c in _chunks(client, docs["v2"]) if c["chunk_id"] == cid)
    assert chunk["nhan_sua_tay"] and chunk["safety_tier"] == "HIGH_RISK_WARNING"

    assert client.delete(f"/api/v1/admin/knowledge/documents/{docs['v2']['ma']}", headers=_h()).status_code == 422
    assert client.delete(f"/api/v1/admin/knowledge/documents/{docs['v1']['ma']}", headers=_h()).status_code == 204
    assert set(_docs(client)) == {"v2"}


def test_rejects_duplicate_version_non_pdf_bad_pages_and_non_admin(client):
    assert _upload(client, "v1").status_code == 202
    r = client.post("/api/v1/admin/knowledge/documents", headers=_h(),
                    data={"khoa_tai_lieu": "test upload", "nhan_phien_ban": "v9", "trang_cap_cuu": "38-a"},
                    files={"file": ("a.pdf", PDF, "application/pdf")})
    assert r.status_code == 422 and "Dải trang" in r.json()["detail"]
    assert _upload(client, "v1").status_code == 409
    r = client.post("/api/v1/admin/knowledge/documents", headers=_h(),
                    data={"khoa_tai_lieu": "test upload", "nhan_phien_ban": "x"},
                    files={"file": ("a.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 422
    assert client.get("/api/v1/admin/knowledge/documents", headers=_h(str(NURSE_HA), "dieu_duong")).status_code == 403


def test_processing_error_is_reported(client, monkeypatch):
    from src.modules.knowledge.ingest import pipeline

    def boom(*a, **k):
        raise ValueError("PDF scan, không có lớp chữ")
    monkeypatch.setattr(pipeline, "pdf_to_rows", boom)
    _upload(client, "loi")
    d = _docs(client)["loi"]
    assert (d["trang_thai"], d["trang_thai_xu_ly"]) == ("NHAP", "LOI") and "lớp chữ" in d["loi_xu_ly"]
