"""tin nhắn nhân viên trong chat_messages + thông báo tin_nhan_moi

Điều dưỡng/bác sĩ nhắn cho bệnh nhân trong cùng hội thoại với trợ lý, gắn với hồ sơ ca.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("nguoi_gui_id", sa.UUID(), sa.ForeignKey("users.ma"), nullable=True))
    op.add_column("chat_messages", sa.Column("ma_ho_so", sa.UUID(), sa.ForeignKey("care_cases.ma"), nullable=True))
    op.create_index("ix_chat_messages_ma_ho_so", "chat_messages", ["ma_ho_so"])
    op.drop_constraint("ck_chat_messages_vai_tro", "chat_messages", type_="check")
    op.create_check_constraint("ck_chat_messages_vai_tro", "chat_messages",
                               "vai_tro_nguoi_gui IN ('benh_nhan','tro_ly','nhan_vien')")
    op.create_check_constraint("ck_chat_messages_nhan_vien", "chat_messages",
                               "(vai_tro_nguoi_gui = 'nhan_vien') = (nguoi_gui_id IS NOT NULL)")
    op.drop_constraint("ck_notifications_loai", "notifications", type_="check")
    op.create_check_constraint("ck_notifications_loai", "notifications",
                               "loai IN ('nhac_thuoc','nhac_theo_doi','ho_so_moi','ket_thuc_dot','tin_nhan_moi')")


def downgrade() -> None:
    op.drop_constraint("ck_notifications_loai", "notifications", type_="check")
    op.create_check_constraint("ck_notifications_loai", "notifications",
                               "loai IN ('nhac_thuoc','nhac_theo_doi','ho_so_moi','ket_thuc_dot')")
    op.execute("DELETE FROM chat_messages WHERE vai_tro_nguoi_gui = 'nhan_vien'")
    op.drop_constraint("ck_chat_messages_nhan_vien", "chat_messages", type_="check")
    op.drop_constraint("ck_chat_messages_vai_tro", "chat_messages", type_="check")
    op.create_check_constraint("ck_chat_messages_vai_tro", "chat_messages", "vai_tro_nguoi_gui IN ('benh_nhan','tro_ly')")
    op.drop_index("ix_chat_messages_ma_ho_so", "chat_messages")
    op.drop_column("chat_messages", "ma_ho_so")
    op.drop_column("chat_messages", "nguoi_gui_id")
