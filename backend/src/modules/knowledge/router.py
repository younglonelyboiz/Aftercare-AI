"""Admin quản lý tài liệu tri thức: tải PDF (tự ra vector), phiên bản, ẩn/hiện, sửa nhãn kho."""
from __future__ import annotations

import unicodedata
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.knowledge import service

router = APIRouter(prefix="/admin/knowledge", tags=["knowledge-admin"])
viewer_router = APIRouter(prefix="/documents", tags=["knowledge-viewer"])

_DATA_DIR = Path(__file__).resolve().parents[4] / "Data"
# PDF gốc của hai tài liệu trong kho tri thức, khoá theo document_tag của chunk.
SOURCE_PDFS = {
    "byt_1851": _DATA_DIR / "raw" / "Hướng-dẫn-chẩn-đoán-và-điều-trị-Hen-phế-quản-người-lớn-và-trẻ-_12-tuổi.pdf",
    "gina_2023": _DATA_DIR / "GINA-2023-Ban-Dich-Tieng-Viet-Hen-Phe-Quan.pdf",
}

MAX_PDF_BYTES = 50 * 1024 * 1024


class DocumentOut(BaseModel):
    ma: UUID
    khoa_tai_lieu: str
    nhan_phien_ban: str
    ten_tai_lieu: str
    ten_file: str | None = None
    trang_thai: str
    trang_thai_xu_ly: str
    loi_xu_ly: str | None = None
    so_chunk: int | None = None
    tao_luc: datetime | None = None
    duyet_luc: datetime | None = None


class ChunkOut(BaseModel):
    chunk_id: str
    pdf_page: int | None = None
    section_title: str | None = None
    knowledge_store: str | None = None
    safety_tier: str | None = None
    has_table: bool = False
    content: str
    nhan_sua_tay: bool = False
    pdf_pages: list[int] = Field(default_factory=list)
    quality_warnings: list[str] = Field(default_factory=list)
    ocr_corrections: list[dict] = Field(default_factory=list)
    noi_dung_sua_tay: bool = False
    d2q_questions: list[str] = Field(default_factory=list)


class VisibilityIn(BaseModel):
    hien: bool


class ContentIn(BaseModel):
    content: str = Field(min_length=1, max_length=20000)


class QuestionsIn(BaseModel):
    questions: list[str] = Field(default_factory=list, max_length=10)


class RollbackIn(BaseModel):
    khoa_tai_lieu: str


class RelabelIn(BaseModel):
    knowledge_store: str
    safety_tier: str


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_documents(ctx, db)


@router.post("/documents", response_model=DocumentOut, status_code=202)
async def upload_document(background: BackgroundTasks, file: UploadFile = File(...),
                          khoa_tai_lieu: str = Form(...), nhan_phien_ban: str = Form(...),
                          ten_tai_lieu: str = Form(""), trang_cap_cuu: str = Form(""),
                          trang_canh_bao: str = Form(""), ctx: AuthContext = Depends(get_ctx),
                          db: Session = Depends(get_db)):
    data = await file.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        raise service.Invalid("PDF vượt quá 50 MB.")
    out = service.create_upload(ctx, db, khoa_tai_lieu=khoa_tai_lieu, nhan_phien_ban=nhan_phien_ban,
                                ten_tai_lieu=ten_tai_lieu, ten_file=file.filename or "tai_lieu.pdf", pdf_bytes=data,
                                trang_cap_cuu=trang_cap_cuu, trang_canh_bao=trang_canh_bao)
    db.commit()
    crit, warn = out.pop("_pages")
    background.add_task(service.process_upload, out["ma"], crit, warn)
    return out


@router.patch("/documents/{ma}", response_model=DocumentOut)
def set_visibility(ma: UUID, body: VisibilityIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.set_visibility(ctx, db, ma, body.hien)
    db.commit()
    service.reload_corpus()
    return out


@router.delete("/documents/{ma}", status_code=204)
def delete_document(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    service.delete_document(ctx, db, ma)
    db.commit()
    service.reload_corpus()


@router.get("/documents/{ma}/chunks", response_model=list[ChunkOut])
def document_chunks(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.document_chunks(ctx, db, ma)


@router.patch("/chunks/{chunk_id}")
def relabel_chunk(chunk_id: str, body: RelabelIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.relabel_chunk(ctx, db, chunk_id, body.knowledge_store, body.safety_tier)
    db.commit()
    service.reload_corpus()
    return out


@router.post("/documents/{ma}/approve", response_model=DocumentOut)
def approve_document(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Duyệt bản chờ duyệt (hoặc kích hoạt lại bản cũ). Bản đang hiện cùng khoá chuyển HET_HIEU_LUC."""
    out = service.approve_document(ctx, db, ma)
    db.commit()
    service.reload_corpus()
    return out


@router.post("/rollback", response_model=DocumentOut)
def rollback_document(body: RollbackIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.rollback_document(ctx, db, body.khoa_tai_lieu)
    db.commit()
    service.reload_corpus()
    return out


@router.put("/chunks/{chunk_id}/content")
def edit_chunk_content(chunk_id: str, body: ContentIn, ctx: AuthContext = Depends(get_ctx),
                       db: Session = Depends(get_db)):
    out = service.edit_chunk_content(ctx, db, chunk_id, body.content)
    db.commit()
    service.reload_corpus()
    return out


@router.put("/chunks/{chunk_id}/questions")
def set_chunk_questions(chunk_id: str, body: QuestionsIn, ctx: AuthContext = Depends(get_ctx),
                        db: Session = Depends(get_db)):
    out = service.set_chunk_questions(ctx, db, chunk_id, body.questions)
    db.commit()
    service.reload_corpus()
    return out


def _resolve_pdf(path: Path) -> Path | None:
    """Tìm file theo tên đã chuẩn hoá Unicode: tên tiếng Việt trên đĩa có thể lưu dạng NFD."""
    if path.is_file():
        return path
    want = unicodedata.normalize("NFC", path.name)
    if path.parent.is_dir():
        for f in path.parent.iterdir():
            if unicodedata.normalize("NFC", f.name) == want and f.is_file():
                return f
    return None


@router.get("/documents/{ma}/pdf")
def document_pdf(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """PDF gốc của đúng phiên bản (cả bản chờ duyệt), để quản trị viên đối chiếu với các đoạn đã bóc."""
    src, tag = service.document_pdf_source(ctx, db, ma)
    path = Path(src) if src and Path(src).is_file() else None
    if path is None and src is None and tag in SOURCE_PDFS:  # hai tài liệu nạp sẵn không lưu đường dẫn
        path = _resolve_pdf(SOURCE_PDFS[tag])
    if path is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy file PDF gốc")
    return FileResponse(path, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{ma}.pdf"'})


@viewer_router.get("/view/{document_tag}")
def view_document(document_tag: str, ctx: AuthContext = Depends(get_ctx)):
    """PDF gốc của tài liệu được trích dẫn, để người dùng đối chiếu câu trả lời của trợ lý."""
    path = _resolve_pdf(SOURCE_PDFS[document_tag]) if document_tag in SOURCE_PDFS else None
    if path is None:  # tài liệu do admin tải lên và đã duyệt
        src = service.approved_pdf_path(document_tag)
        path = Path(src) if src and Path(src).is_file() else None
    if path is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu")
    return FileResponse(path, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{document_tag}.pdf"'})


@viewer_router.get("/chunks/{chunk_id}")
def chunk_text(chunk_id: str, ctx: AuthContext = Depends(get_ctx)):
    """Nội dung chunk được trích dẫn (chỉ đọc), để tô sáng đoạn văn trong PDF."""
    data = service.chunk_text(chunk_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy đoạn tài liệu")
    return data
