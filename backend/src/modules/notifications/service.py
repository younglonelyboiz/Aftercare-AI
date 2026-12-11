"""Public API của notifications: tạo (idempotent), liệt kê, đánh dấu đã đọc, phát hành."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.errors import Forbidden, NotFound
from src.core.security import AuthContext
from src.modules.notifications import repository as repo

LOAI = ("nhac_thuoc", "nhac_theo_doi", "ho_so_moi", "ket_thuc_dot", "tin_nhan_moi", "nhac_tai_kham")


@contextmanager
def _scope(session: Session | None):
    if session is not None:
        yield session
    else:
        with UnitOfWork() as uow:
            yield uow.session


def _med_slot(n) -> dict | None:
    """Nhắc thuốc: liều nào cần ghi khi bệnh nhân xác nhận (khóa `nhac:{ma_dot}:{med_key}:{ngay}:{gio}`)."""
    khoa = getattr(n, "khoa_chong_trung", None) or ""
    if n.loai != "nhac_thuoc" or not khoa.startswith("nhac:"):
        return None
    parts = khoa.split(":", 3)          # gio "08:00" có dấu ':' nên chỉ tách 3 lần
    if len(parts) != 4:
        return None
    med_key, rest = parts[2], parts[3]
    ngay, _, gio = rest.partition(":")
    return {"med_key": med_key, "ngay_du_kien": ngay, "gio_du_kien": gio} if gio else None


def _dict(n) -> dict:
    return {"ma": n.ma, "loai": n.loai, "noi_dung": n.noi_dung, "du_kien_gui": n.du_kien_gui,
            "trang_thai": n.trang_thai, "da_doc_luc": n.da_doc_luc, "ma_dot": n.ma_dot, "thuoc": _med_slot(n)}


def create(session: Session, *, nguoi_nhan: UUID, loai: str, noi_dung: str, du_kien_gui: datetime, khoa: str,
           ma_dot: UUID | None = None, ma_ho_so: UUID | None = None) -> dict:
    """Nội bộ (worker/service khác). Trùng `khoa` thì trả bản cũ."""
    if loai not in LOAI:
        raise ValueError(f"loai khong hop le: {loai}")
    old = repo.get_by_key(session, khoa)
    if old is not None:
        return _dict(old)
    return _dict(repo.add(session, nguoi_nhan=nguoi_nhan, ma_dot=ma_dot, ma_ho_so=ma_ho_so, loai=loai,
                          noi_dung=noi_dung, du_kien_gui=du_kien_gui, khoa_chong_trung=khoa, trang_thai="CHO_GUI"))


def list_mine(ctx: AuthContext, chi_chua_doc: bool = False, limit: int = 50, session: Session | None = None) -> list[dict]:
    with _scope(session) as s:
        return [_dict(n) for n in repo.list_for_user(s, ctx.user_id, chi_chua_doc, limit)]


def mark_read(ctx: AuthContext, ma: UUID, session: Session | None = None) -> dict:
    with _scope(session) as s:
        n = repo.get(s, ma)
        if n is None:
            raise NotFound("Không tìm thấy thông báo.")
        if n.nguoi_nhan != ctx.user_id:
            raise Forbidden("Không phải thông báo của bạn.")
        if n.da_doc_luc is None:
            n.da_doc_luc = datetime.now(timezone.utc)
            s.flush()
        return _dict(n)


def dispatch_due(session: Session, now: datetime | None = None) -> int:
    """Phát hành thông báo đến hạn: CHO_GUI -> DA_GUI. TODO: gọi kênh đẩy thật (push/email); hiện chỉ đổi trạng thái
    (in-app: client tự GET /notifications). Lỗi phát hành không được quy thành bệnh nhân không phản hồi (BR-22)."""
    n = 0
    for notif in repo.list_due(session, now or datetime.now(timezone.utc)):
        notif.trang_thai = "DA_GUI"
        n += 1
    session.flush()
    return n


def cancel_pending(session: Session, khoa_prefix: str) -> int:
    """Hủy nhắc chưa gửi (CHO_GUI -> DA_HUY) có khóa chống trùng bắt đầu bằng `khoa_prefix`,
    ví dụ `nhac:{ma_dot}:{med_key}:` khi mục thuốc hết hiệu lực. Nội bộ, không kiểm quyền. Trả số thông báo đã hủy."""
    if not khoa_prefix:
        raise ValueError("khoa_prefix khong duoc rong")
    return repo.cancel_pending(session, khoa_prefix=khoa_prefix)


def drop_pending(session: Session, khoa_prefix: str) -> int:
    """Xóa nhắc chưa gửi theo tiền tố khóa, để khóa đó tạo lại được (dùng khi đổi lịch tái khám:
    đổi A -> B -> A thì nhắc của A phải sinh lại). Nội bộ. Trả số thông báo đã xóa."""
    if not khoa_prefix:
        raise ValueError("khoa_prefix khong duoc rong")
    return repo.delete_pending(session, khoa_prefix=khoa_prefix)


def cancel_pending_for_episode(session: Session, ma_dot: UUID) -> int:
    """Hủy mọi thông báo CHO_GUI của đợt (khi kết thúc đợt). Nội bộ."""
    return repo.cancel_pending(session, ma_dot=ma_dot)
