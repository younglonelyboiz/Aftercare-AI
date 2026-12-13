"""Lịch tái khám trên đợt theo dõi (không thêm bảng) + loại thông báo nhac_tai_kham

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_LOAI_CU = "loai IN ('nhac_thuoc','nhac_theo_doi','ho_so_moi','ket_thuc_dot','tin_nhan_moi')"
_LOAI_MOI = "loai IN ('nhac_thuoc','nhac_theo_doi','ho_so_moi','ket_thuc_dot','tin_nhan_moi','nhac_tai_kham')"


def upgrade() -> None:
    op.add_column("care_episodes", sa.Column("tai_kham_luc", sa.DateTime(timezone=True), nullable=True))
    op.add_column("care_episodes", sa.Column("noi_tai_kham", sa.Text(), nullable=True))
    op.add_column("care_episodes", sa.Column("ghi_chu_tai_kham", sa.Text(), nullable=True))
    op.drop_constraint("ck_notifications_loai", "notifications", type_="check")
    op.create_check_constraint("ck_notifications_loai", "notifications", _LOAI_MOI)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE loai = 'nhac_tai_kham'")
    op.drop_constraint("ck_notifications_loai", "notifications", type_="check")
    op.create_check_constraint("ck_notifications_loai", "notifications", _LOAI_CU)
    for c in ("ghi_chu_tai_kham", "noi_tai_kham", "tai_kham_luc"):
        op.drop_column("care_episodes", c)
