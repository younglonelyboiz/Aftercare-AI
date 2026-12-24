"""A13 — Knowledge: tìm kiếm tài liệu đã duyệt (BM25 + dense + RRF + rerank).

Mô hình nặng chỉ nạp ở lần gọi `search` đầu tiên (không nạp lúc import).
"""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Optional

from src.core.errors import Conflict, DomainError, Forbidden, NotFound
from src.core.security import AuthContext
from src.modules.assistant.schemas import Evidence

_retriever = None
_lock = threading.Lock()


def _get_retriever():
    global _retriever
    if _retriever is None:
        with _lock:
            if _retriever is None:
                from src.modules.knowledge.retriever import PgVectorRetriever
                _retriever = PgVectorRetriever()
    return _retriever


def set_retriever(retriever) -> None:
    """Tiêm retriever giả (test)."""
    global _retriever
    _retriever = retriever


def search(query: str, ctx: AuthContext, top_k: int = 5) -> list[Evidence]:
    """Hybrid search chỉ trên đoạn đã duyệt (A10).

    Tập chunk đã duyệt được truyền vào retriever để lọc trước khi lấy ứng viên dense/BM25,
    nên chunk chưa duyệt không chiếm chỗ trong pool rerank. Vòng lọc phía dưới giữ lại làm
    lớp bảo vệ thứ hai (retriever giả trong test hoặc nội dung đổi giữa hai lần đọc).
    """
    approved = approved_chunk_ids()
    if not approved:
        return []
    chunks = _get_retriever().retrieve(query, top_k=top_k, allowed_ids=approved)
    out: list[Evidence] = []
    for c in chunks:
        cid = str(c["chunk_id"])
        if cid not in approved:
            continue
        text = c["content"]
        out.append(Evidence(kind="tai_lieu", ref_id=cid, text=text, hash=content_hash(text)))
        if len(out) >= top_k:
            break
    return out


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approved_chunk_ids(session=None) -> set[str]:
    """A10: chunk thuộc tài liệu DA_DUYET và mã băm lúc liên kết vẫn khớp nội dung hiện tại."""
    from src.modules.knowledge import repository

    with _scope(session) as s:
        return repository.approved_chunk_ids(s)


def is_snapshot_valid(snapshot: dict, session=None) -> bool:
    """A10 cho cache hit: mọi chunk trong snapshot vẫn được duyệt và nội dung không đổi (so hash).

    snapshot = {"chunks": {chunk_id: sha256(content)}, ...}. Snapshot rỗng/sai dạng → False.
    """
    from src.modules.knowledge import repository

    chunks = (snapshot or {}).get("chunks")
    if not isinstance(chunks, dict) or not chunks:
        return False
    try:
        with _scope(session) as s:
            approved = repository.approved_chunk_ids(s)
            current = repository.chunk_hashes(s, list(chunks))
    except Exception:
        return False  # không xác minh được → MISS
    return all(cid in approved and current.get(cid) == h for cid, h in chunks.items())


def _scope(session):
    from contextlib import nullcontext

    if session is not None:
        return nullcontext(session)
    from src.core.db import get_session_factory
    return get_session_factory()()


def embed(text: str) -> list[float]:
    """Embedding bge-m3 (1024 chiều) dùng chung cho cache L2 và plan cache gần đúng. Nạp model lười."""
    from src.modules.knowledge.embedder import BGEM3Embedder

    return list(BGEM3Embedder().embed_text(text))


def register_existing_chunks(session, nguoi_duyet=None, phien_ban: str = "ingest-v1") -> dict:
    """Đăng ký các chunk đã ingest thành tài liệu DA_DUYET (mỗi document_name một tài liệu). Idempotent.

    Chỉ ghi knowledge_documents / knowledge_chunk_links; không đụng medical_knowledge_chunks.
    """
    from datetime import datetime, timezone

    from src.modules.knowledge import repository

    stats = {"documents": 0, "chunks": 0}
    for name, items in repository.chunks_by_document_name(session).items():
        doc = repository.get_document_by_key(session, name, phien_ban)
        if doc is None:
            doc = repository.add_document(
                session, khoa_tai_lieu=name, nhan_phien_ban=phien_ban, trang_thai="DA_DUYET", phien_duyet=1,
                nguoi_duyet=nguoi_duyet, duyet_luc=datetime.now(timezone.utc),
                ma_bam_noi_dung=content_hash("".join(c for _, c in sorted(items))))
        for cid, content in items:
            repository.link_chunk(session, doc.ma, cid, content)
        stats["documents"] += 1
        stats["chunks"] += len(items)
    return stats


def revoke_document(session, ma_tai_lieu) -> bool:
    """Thu hồi tài liệu: chunk của nó không còn được phục vụ, cache có snapshot chứa nó thành MISS."""
    from src.modules.knowledge import repository

    return repository.set_status(session, ma_tai_lieu, "THU_HOI") is not None


def evidence_for(chunk_ids: list[str], session=None) -> list[Evidence]:
    """Nạp nội dung hiện hành của các chunk (để Output Guard kiểm lại cache hit trên nguồn hiện tại)."""
    from sqlalchemy import select

    from src.modules.knowledge.models import MedicalKnowledgeChunk

    with _scope(session) as s:
        rows = s.execute(select(MedicalKnowledgeChunk.chunk_id, MedicalKnowledgeChunk.content)
                         .where(MedicalKnowledgeChunk.chunk_id.in_(chunk_ids)))
        return [Evidence(kind="tai_lieu", ref_id=cid, text=t, hash=content_hash(t)) for cid, t in rows]


def citation_meta(chunk_ids: list[str], session=None) -> dict[str, dict]:
    """document_tag / document_name / pdf_page của các chunk, để trích dẫn mở đúng PDF và trang."""
    from sqlalchemy import select

    from src.modules.knowledge.models import MedicalKnowledgeChunk as C

    if not chunk_ids:
        return {}
    with _scope(session) as s:
        rows = s.execute(select(C.chunk_id, C.document_tag, C.document_name, C.pdf_page)
                         .where(C.chunk_id.in_(chunk_ids)))
        return {cid: {"document_tag": tag, "document_name": name, "pdf_page": page}
                for cid, tag, name, page in rows}


def chunk_text(chunk_id: str, session=None) -> dict | None:
    """Nội dung một chunk, để trình xem PDF tô sáng đúng đoạn trợ lý đã dùng."""
    from sqlalchemy import select

    from src.modules.knowledge.models import MedicalKnowledgeChunk as C

    with _scope(session) as s:
        r = s.execute(select(C.chunk_id, C.content, C.pdf_page, C.document_tag, C.meta)
                      .where(C.chunk_id == chunk_id)).first()
    if r is None:
        return None
    return {"chunk_id": r.chunk_id, "content": r.content or "", "pdf_page": r.pdf_page,
            "document_tag": r.document_tag,
            "pdf_pages": (r.meta or {}).get("pdf_pages", [r.pdf_page] if r.pdf_page else [])}


def approved_pdf_path(document_tag: str, session=None) -> str | None:
    """File PDF của tài liệu tải lên đang DA_DUYET có slug(khoá) = document_tag (chunk của tài liệu tải lên mang tag này)."""
    from src.modules.knowledge import repository
    from src.modules.knowledge.ingest.pipeline import slug
    from src.modules.knowledge.models import KnowledgeDocument
    from sqlalchemy import select

    with _scope(session) as s:
        for d in s.execute(select(KnowledgeDocument).where(KnowledgeDocument.trang_thai == "DA_DUYET")).scalars():
            if d.dia_chi_nguon and slug(d.khoa_tai_lieu) == document_tag:
                return d.dia_chi_nguon
    return None


# ---- Quản lý tài liệu (admin): tải PDF -> vector, phiên bản, ẩn/hiện ----
#
# Trạng thái (cột có sẵn trang_thai):
#   NHAP          đang xử lý, xử lý lỗi, hoặc đã xử lý xong và CHỜ DUYỆT (trang_thai_xu_ly = XONG).
#                 Chunk NHAP đã có vector/BM25 (staging) nhưng không bao giờ được tìm thấy.
#   DA_DUYET      đang hiện: chatbot dùng được. Mỗi khoá tài liệu tối đa một phiên bản hiện.
#                 Chỉ quản trị viên kích hoạt (approve_document), sau khi kiểm tra index đầy đủ.
#   HET_HIEU_LUC  bị phiên bản mới hơn thay thế khi duyệt; kích hoạt lại = rollback
#   THU_HOI       admin ẩn tay
# Mọi lần đổi trạng thái tăng phien_duyet (repository.set_status) -> cache có snapshot cũ tự MISS.

STORAGE_DIR = Path(__file__).resolve().parents[3] / "storage" / "knowledge"
_ingest_lock = threading.Lock()


class Invalid(DomainError):
    status_code = 422
    code = "invalid"   # một PDF một lúc: Docling + bge-m3 cùng GPU 4GB


def _ensure_admin(ctx: AuthContext) -> None:
    if ctx.role != "quan_tri_vien":
        raise Forbidden("Chỉ quản trị viên được quản lý tài liệu.")


def _doc_dict(d, so_chunk: int | None = None) -> dict:
    return {"ma": d.ma, "khoa_tai_lieu": d.khoa_tai_lieu, "nhan_phien_ban": d.nhan_phien_ban,
            "ten_tai_lieu": d.ten_tai_lieu or d.khoa_tai_lieu, "ten_file": d.ten_file, "trang_thai": d.trang_thai,
            "trang_thai_xu_ly": d.trang_thai_xu_ly, "loi_xu_ly": d.loi_xu_ly,
            "so_chunk": d.so_chunk if d.so_chunk is not None else so_chunk, "tao_luc": d.tao_luc,
            "duyet_luc": d.duyet_luc}


def reload_corpus() -> None:
    """Chunk vừa thêm / đổi nhãn: nạp lại corpus BM25 + metadata của retriever đang chạy (không nạp lại model)."""
    r = _retriever
    if r is not None and hasattr(r, "_load_corpus"):
        with _lock:
            r.chunk_by_id = {}
            r._load_corpus()


def list_documents(ctx: AuthContext, session) -> list[dict]:
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    counts = repository.chunk_counts(session)
    return [_doc_dict(d, counts.get(d.ma, 0)) for d in repository.list_documents(session)]


def create_upload(ctx: AuthContext, session, *, khoa_tai_lieu: str, nhan_phien_ban: str, ten_tai_lieu: str,
                  ten_file: str, pdf_bytes: bytes, trang_cap_cuu: str = "", trang_canh_bao: str = "") -> dict:
    """Lưu PDF + tạo bản ghi NHAP/DANG_XU_LY. Gọi process_upload (nền) sau khi commit.

    trang_cap_cuu / trang_canh_bao: dải trang "38-46, 49" -> KHO_1 (CRITICAL / HIGH_RISK); trang khác KHO_2.
    """
    from src.modules.knowledge.ingest.labeler import parse_pages
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    khoa, nhan, ten = khoa_tai_lieu.strip(), nhan_phien_ban.strip(), (ten_tai_lieu or "").strip()
    if not khoa or not nhan:
        raise Invalid("Thiếu khoá tài liệu hoặc nhãn phiên bản.")
    if not pdf_bytes.startswith(b"%PDF"):
        raise Invalid("File tải lên không phải PDF.")
    try:
        crit, warn = parse_pages(trang_cap_cuu), parse_pages(trang_canh_bao)
    except ValueError as exc:
        raise Invalid(str(exc)) from exc
    if repository.get_document_by_key(session, khoa, nhan) is not None:
        raise Conflict(f"Tài liệu '{khoa}' đã có phiên bản '{nhan}'.")
    if not ten:  # phiên bản mới của tài liệu cũ: giữ tên hiển thị cũ để trích dẫn nhất quán
        prev = repository.versions_of(session, khoa)
        ten = next((v.ten_tai_lieu for v in prev if v.ten_tai_lieu), None) or khoa
    d = repository.add_document(session, khoa_tai_lieu=khoa, nhan_phien_ban=nhan, ten_tai_lieu=ten,
                                ten_file=ten_file, trang_thai="NHAP", trang_thai_xu_ly="DANG_XU_LY",
                                nguoi_duyet=ctx.user_id, ma_bam_noi_dung=hashlib.sha256(pdf_bytes).hexdigest())
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    path = STORAGE_DIR / f"{d.ma}.pdf"
    path.write_bytes(pdf_bytes)
    d.dia_chi_nguon = str(path)
    return {**_doc_dict(d, 0), "_pages": (crit, warn)}


def _show(session, d, nguoi_duyet=None) -> None:
    """Hiện một phiên bản; phiên bản đang hiện khác của cùng khoá -> HET_HIEU_LUC.

    Kiểm tra index trước: nếu bản mới chưa đầy đủ thì báo lỗi và bản cũ vẫn phục vụ.
    """
    from datetime import datetime, timezone

    from src.modules.knowledge import repository
    problems = repository.index_problems(session, d.ma)
    if problems:
        raise Invalid("Chưa thể kích hoạt, index chưa đầy đủ: " + "; ".join(problems[:5]))
    for other in repository.versions_of(session, d.khoa_tai_lieu):
        if other.ma != d.ma and other.trang_thai == "DA_DUYET":
            repository.set_status(session, other.ma, "HET_HIEU_LUC")
    repository.set_status(session, d.ma, "DA_DUYET")
    d.duyet_luc = datetime.now(timezone.utc)
    if nguoi_duyet is not None:
        d.nguoi_duyet = nguoi_duyet


def process_upload(ma_tai_lieu, critical_pages=frozenset(), warning_pages=frozenset(),
                   embed_batch=None, to_rows=None) -> None:
    """Chạy nền: PDF -> chunk -> vector -> DB (staging). Xong thì ở trạng thái NHAP chờ duyệt;
    phiên bản đang hiện của cùng khoá vẫn phục vụ. Lỗi ghi vào loi_xu_ly."""
    from src.modules.knowledge import repository
    from src.modules.knowledge.ingest import pipeline

    if embed_batch is None:
        from src.modules.knowledge.embedder import BGEM3Embedder
        embed_batch = BGEM3Embedder().embed_batch
    to_rows = to_rows or pipeline.pdf_to_rows
    with _ingest_lock, _scope(None) as s:
        d = repository.get_document(s, ma_tai_lieu)
        if d is None:
            return
        try:
            rows = to_rows(d.dia_chi_nguon, d.ma, d.khoa_tai_lieu, d.ten_tai_lieu or d.khoa_tai_lieu,
                           d.nhan_phien_ban, embed_batch, set(critical_pages), set(warning_pages))
            _attach_questions(rows)
            repository.insert_chunks(s, d.ma, rows)
            d.so_chunk = len(rows)
            d.trang_thai_xu_ly, d.loi_xu_ly = "XONG", None
            s.commit()
        except Exception as exc:  # noqa: BLE001 - mọi lỗi đều phải hiện cho admin, không để kẹt DANG_XU_LY
            s.rollback()
            d = repository.get_document(s, ma_tai_lieu)
            d.trang_thai_xu_ly, d.loi_xu_ly = "LOI", f"{type(exc).__name__}: {exc}"[:2000]
            s.commit()
            return
    reload_corpus()


def _attach_questions(rows: list[dict], generate=None) -> None:
    """KNOWLEDGE_D2Q=1: sinh câu hỏi kiểu người bệnh cho từng đoạn, lưu vào metadata (không đổi nội dung)."""
    from src.modules.knowledge.ingest import doc2query
    if not doc2query.enabled() or not rows:
        return
    qs = doc2query.questions_for(rows, generate)
    for r, q in zip(rows, qs):
        r["meta"] = {**(r.get("meta") or {}), "d2q_questions": q, "d2q_model": doc2query.model(),
                     "d2q_prompt_version": doc2query.PROMPT_VERSION}


def set_chunk_questions(ctx: AuthContext, session, chunk_id: str, questions: list[str]) -> dict:
    """Admin sửa/xoá câu hỏi Doc2Query của đoạn trong bản chưa hiện (chỉ ảnh hưởng chỉ mục BM25)."""
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    c = repository.get_chunk(session, chunk_id)
    if c is None:
        raise NotFound("Không tìm thấy đoạn tài liệu.")
    d = repository.document_of_chunk(session, chunk_id)
    if d is None or d.trang_thai == "DA_DUYET":
        raise Invalid("Chỉ sửa được câu hỏi của phiên bản chưa hiện. Hãy ẩn phiên bản trước.")
    qs = [" ".join(q.split()) for q in questions if q and q.strip()][:10]
    c.meta = {**(c.meta or {}), "d2q_questions": qs, "d2q_sua_tay": True}
    return {"chunk_id": chunk_id, "d2q_questions": qs}


def set_visibility(ctx: AuthContext, session, ma_tai_lieu, hien: bool) -> dict:
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    d = repository.get_document(session, ma_tai_lieu)
    if d is None:
        raise NotFound("Không tìm thấy tài liệu.")
    if d.trang_thai_xu_ly != "XONG":
        raise Invalid("Tài liệu chưa xử lý xong, chưa thể ẩn/hiện.")
    if hien:
        _show(session, d, nguoi_duyet=ctx.user_id)
    elif d.trang_thai == "DA_DUYET":
        repository.set_status(session, d.ma, "THU_HOI")
    return _doc_dict(d)


def approve_document(ctx: AuthContext, session, ma_tai_lieu) -> dict:
    """Duyệt và kích hoạt một phiên bản (bản chờ duyệt, hoặc bản cũ để rollback)."""
    return set_visibility(ctx, session, ma_tai_lieu, True)


def rollback_document(ctx: AuthContext, session, khoa_tai_lieu: str) -> dict:
    """Quay lại phiên bản được duyệt gần nhất trước bản đang hiện của khoá tài liệu."""
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    olds = [v for v in repository.versions_of(session, khoa_tai_lieu)
            if v.trang_thai == "HET_HIEU_LUC" and v.trang_thai_xu_ly == "XONG" and v.duyet_luc is not None]
    if not olds:
        raise Invalid("Không có phiên bản cũ để quay lại.")
    prev = max(olds, key=lambda v: v.duyet_luc)
    return set_visibility(ctx, session, prev.ma, True)


def edit_chunk_content(ctx: AuthContext, session, chunk_id: str, content: str, embed_text=None) -> dict:
    """Sửa nội dung đoạn trong bản chưa hiện (nháp / bị thay thế / đã ẩn).

    Tạo lại vector và mã băm liên kết ngay; router gọi reload_corpus để BM25 dùng nội dung mới.
    Không cho sửa bản đang hiện: sửa phải qua bản nháp rồi duyệt lại.
    """
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    content = (content or "").strip()
    if not content:
        raise Invalid("Nội dung đoạn không được để trống.")
    c = repository.get_chunk(session, chunk_id)
    if c is None:
        raise NotFound("Không tìm thấy đoạn tài liệu.")
    d = repository.document_of_chunk(session, chunk_id)
    if d is None or d.trang_thai == "DA_DUYET":
        raise Invalid("Chỉ sửa được nội dung của phiên bản chưa hiện. Hãy ẩn phiên bản trước.")
    if content == c.content:
        return {"chunk_id": chunk_id, "content": content}
    if embed_text is None:
        from src.modules.knowledge.embedder import BGEM3Embedder
        embed_text = BGEM3Embedder().embed_text
    old = c.content
    c.embedding = list(embed_text(content))
    c.content, c.char_count = content, len(content)
    c.meta = {**(c.meta or {}), "noi_dung_sua_tay": True, "noi_dung_goc_sha256": content_hash(old)}
    repository.relink_chunk(session, chunk_id, content)
    return {"chunk_id": chunk_id, "content": content}


def delete_document(ctx: AuthContext, session, ma_tai_lieu) -> None:
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    d = repository.get_document(session, ma_tai_lieu)
    if d is None:
        raise NotFound("Không tìm thấy tài liệu.")
    if d.trang_thai == "DA_DUYET" or d.trang_thai_xu_ly == "DANG_XU_LY":
        raise Invalid("Chỉ xoá được phiên bản đang ẩn hoặc xử lý lỗi. Hãy ẩn trước.")
    path = d.dia_chi_nguon
    repository.delete_document(session, d.ma)
    if path and str(path).startswith(str(STORAGE_DIR)):
        Path(path).unlink(missing_ok=True)


def document_chunks(ctx: AuthContext, session, ma_tai_lieu) -> list[dict]:
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    return [{"chunk_id": c.chunk_id, "pdf_page": c.pdf_page, "section_title": c.section_title,
             "knowledge_store": c.knowledge_store, "safety_tier": c.safety_tier, "has_table": bool(c.has_table),
             "content": c.content, "nhan_sua_tay": bool((c.meta or {}).get("nhan_sua_tay")),
             "pdf_pages": (c.meta or {}).get("pdf_pages", [c.pdf_page] if c.pdf_page else []),
             "quality_warnings": (c.meta or {}).get("quality_warnings", []),
             "noi_dung_sua_tay": bool((c.meta or {}).get("noi_dung_sua_tay")),
             "d2q_questions": (c.meta or {}).get("d2q_questions", []),
             "ocr_corrections": (c.meta or {}).get("ocr_corrections", [])}
            for c in repository.document_chunks(session, ma_tai_lieu)]


def document_pdf_source(ctx: AuthContext, session, ma_tai_lieu) -> tuple[str | None, str | None]:
    """(đường dẫn file tải lên, document_tag) của đúng phiên bản này, kể cả bản chờ duyệt: admin đối chiếu trước khi duyệt."""
    from src.modules.knowledge import repository
    _ensure_admin(ctx)
    d = repository.get_document(session, ma_tai_lieu)
    if d is None:
        raise NotFound("Không tìm thấy tài liệu.")
    tag = next((c.document_tag for c in repository.document_chunks(session, ma_tai_lieu) if c.document_tag), None)
    return d.dia_chi_nguon, tag


def relabel_chunk(ctx: AuthContext, session, chunk_id: str, knowledge_store: str, safety_tier: str) -> dict:
    """Admin sửa nhãn kho / mức an toàn. Nội dung không đổi nên mã băm liên kết vẫn hợp lệ."""
    from src.modules.knowledge import repository
    from src.modules.knowledge.ingest.labeler import STORES, TIERS
    _ensure_admin(ctx)
    if knowledge_store not in STORES or safety_tier not in TIERS:
        raise Invalid("Kho hoặc mức an toàn không hợp lệ.")
    c = repository.get_chunk(session, chunk_id)
    if c is None:
        raise NotFound("Không tìm thấy đoạn tài liệu.")
    c.knowledge_store, c.safety_tier = knowledge_store, safety_tier
    c.meta = {**(c.meta or {}), "knowledge_store": knowledge_store, "safety_tier": safety_tier, "nhan_sua_tay": True}
    d = repository.document_of_chunk(session, chunk_id)
    if d is not None and d.trang_thai == "DA_DUYET":
        repository.set_status(session, d.ma, "DA_DUYET")   # tăng phien_duyet -> cache cũ MISS
    return {"chunk_id": chunk_id, "knowledge_store": knowledge_store, "safety_tier": safety_tier}
