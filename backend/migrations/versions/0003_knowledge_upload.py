"""knowledge_documents: theo dõi xử lý PDF admin tải lên (không thêm bảng)

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_documents", sa.Column("ten_tai_lieu", sa.Text(), nullable=True))
    op.add_column("knowledge_documents", sa.Column("ten_file", sa.Text(), nullable=True))
    op.add_column("knowledge_documents", sa.Column("trang_thai_xu_ly", sa.String(), nullable=False,
                                                   server_default="XONG"))
    op.add_column("knowledge_documents", sa.Column("loi_xu_ly", sa.Text(), nullable=True))
    op.add_column("knowledge_documents", sa.Column("so_chunk", sa.Integer(), nullable=True))
    op.create_check_constraint("ck_knowledge_documents_trang_thai_xu_ly", "knowledge_documents",
                               "trang_thai_xu_ly IN ('DANG_XU_LY','XONG','LOI')")


def downgrade() -> None:
    op.drop_constraint("ck_knowledge_documents_trang_thai_xu_ly", "knowledge_documents", type_="check")
    for c in ("so_chunk", "loi_xu_ly", "trang_thai_xu_ly", "ten_file", "ten_tai_lieu"):
        op.drop_column("knowledge_documents", c)
