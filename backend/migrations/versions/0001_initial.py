"""initial schema (18 bang)

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('agent_plan_templates',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('khoa_plan', sa.String(), nullable=False),
    sa.Column('intent', sa.String(), nullable=False),
    sa.Column('task_keywords', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=False),
    sa.Column('plan_template', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('versions', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('so_lan_dung', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('so_lan_thanh_cong', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('het_han_luc', sa.DateTime(timezone=True), nullable=False),
    sa.Column('vo_hieu_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("intent IN ('kien_thuc_chung','ca_nhan_ke_hoach')", name='ck_agent_plan_templates_intent'),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('khoa_plan')
    )
    op.create_index('ix_agent_plan_templates_embedding_hnsw', 'agent_plan_templates', ['embedding'], unique=False, postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_index('ix_agent_plan_templates_intent', 'agent_plan_templates', ['intent'], unique=False)
    # medical_knowledge_chunks: kho vector của pipeline ingestion (đã có dữ liệu).
    # Chỉ tạo khi CHƯA có, đúng schema của ingestion; không bao giờ sửa/xóa bảng đã tồn tại.
    if not sa.inspect(op.get_bind()).has_table('medical_knowledge_chunks'):
        op.create_table('medical_knowledge_chunks',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('chunk_id', sa.String(64), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=True),
        sa.Column('page_index', sa.Integer()), sa.Column('pdf_page', sa.Integer()),
        sa.Column('printed_page', sa.Integer()), sa.Column('document_tag', sa.String(50)),
        sa.Column('document_name', sa.Text()), sa.Column('knowledge_store', sa.String(64)),
        sa.Column('safety_tier', sa.String(64)), sa.Column('section_title', sa.Text()),
        sa.Column('has_table', sa.Boolean()), sa.Column('char_count', sa.Integer()),
        sa.Column('citation', sa.Text()),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('chunk_id')
        )
        op.execute("CREATE INDEX idx_medical_knowledge_chunks_hnsw_embedding ON medical_knowledge_chunks "
                   "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)")
    op.create_table('query_cache_entries',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('khoa_exact', sa.String(), nullable=False),
    sa.Column('cau_hoi_chuan_hoa', sa.Text(), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=False),
    sa.Column('intent', sa.String(), nullable=False),
    sa.Column('ngon_ngu', sa.String(), nullable=False),
    sa.Column('cau_tra_loi', sa.Text(), nullable=False),
    sa.Column('source_snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('versions', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('so_lan_hit', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('het_han_luc', sa.DateTime(timezone=True), nullable=False),
    sa.Column('vo_hieu_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('khoa_exact')
    )
    op.create_index('ix_query_cache_embedding_hnsw', 'query_cache_entries', ['embedding'], unique=False, postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_index('ix_query_cache_source_snapshot_gin', 'query_cache_entries', ['source_snapshot'], unique=False, postgresql_using='gin', postgresql_ops={'source_snapshot': 'jsonb_path_ops'})
    op.create_table('users',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ten_dang_nhap', sa.String(), nullable=False),
    sa.Column('mat_khau_bam', sa.Text(), nullable=False),
    sa.Column('ten_hien_thi', sa.String(), nullable=False),
    sa.Column('vai_tro', sa.String(), nullable=False),
    sa.Column('quyen_bo_sung', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('dang_hoat_dong', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("vai_tro IN ('benh_nhan','dieu_duong','bac_si','quan_tri_vien')", name='ck_users_vai_tro'),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('ten_dang_nhap')
    )
    op.create_table('knowledge_documents',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('khoa_tai_lieu', sa.String(), nullable=False),
    sa.Column('nhan_phien_ban', sa.String(), nullable=False),
    sa.Column('dia_chi_nguon', sa.Text(), nullable=True),
    sa.Column('ma_bam_noi_dung', sa.String(), nullable=True),
    sa.Column('trang_thai', sa.String(), nullable=False),
    sa.Column('phien_duyet', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('nguoi_duyet', sa.UUID(), nullable=True),
    sa.Column('duyet_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("trang_thai IN ('NHAP','DA_DUYET','THU_HOI','HET_HIEU_LUC')", name='ck_knowledge_documents_trang_thai'),
    sa.ForeignKeyConstraint(['nguoi_duyet'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('khoa_tai_lieu', 'nhan_phien_ban', name='uq_knowledge_documents_khoa_phien_ban')
    )
    op.create_table('patients',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_tai_khoan', sa.UUID(), nullable=True),
    sa.Column('ma_benh_nhan', sa.String(), nullable=False),
    sa.Column('ho_ten', sa.String(), nullable=False),
    sa.Column('ngay_sinh', sa.Date(), nullable=True),
    sa.Column('so_dien_thoai', sa.String(), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['ma_tai_khoan'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('ma_benh_nhan'),
    sa.UniqueConstraint('ma_tai_khoan')
    )
    op.create_table('care_episodes',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_benh_nhan', sa.UUID(), nullable=False),
    sa.Column('ma_bac_si_phu_trach', sa.UUID(), nullable=False),
    sa.Column('nguoi_tao', sa.UUID(), nullable=False),
    sa.Column('ly_do_bat_dau', sa.String(), nullable=False),
    sa.Column('trang_thai', sa.String(), nullable=False),
    sa.Column('bat_dau_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ket_thuc_du_kien', sa.Date(), nullable=True),
    sa.Column('ket_thuc_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("ly_do_bat_dau IN ('SAU_XUAT_VIEN','SAU_TAI_KHAM')", name='ck_care_episodes_ly_do'),
    sa.CheckConstraint("trang_thai IN ('nhap','dang_theo_doi','da_ket_thuc')", name='ck_care_episodes_trang_thai'),
    sa.ForeignKeyConstraint(['ma_bac_si_phu_trach'], ['users.ma'], ),
    sa.ForeignKeyConstraint(['ma_benh_nhan'], ['patients.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_tao'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma')
    )
    op.create_index('uq_care_episodes_open_per_patient', 'care_episodes', ['ma_benh_nhan'], unique=True, postgresql_where=sa.text("trang_thai <> 'da_ket_thuc'"))
    op.create_table('knowledge_chunk_links',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_tai_lieu', sa.UUID(), nullable=False),
    sa.Column('chunk_id', sa.String(), nullable=False),
    sa.Column('ma_bam_luc_lien_ket', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['chunk_id'], ['medical_knowledge_chunks.chunk_id'], ),
    sa.ForeignKeyConstraint(['ma_tai_lieu'], ['knowledge_documents.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('ma_tai_lieu', 'chunk_id', name='uq_knowledge_chunk_links_tai_lieu_chunk')
    )
    op.create_index('ix_knowledge_chunk_links_chunk_id', 'knowledge_chunk_links', ['chunk_id'], unique=False)
    op.create_table('care_plans',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=False),
    sa.Column('phien_ban', sa.Integer(), nullable=False),
    sa.Column('trang_thai', sa.String(), nullable=False),
    sa.Column('noi_dung', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('nguoi_tao', sa.UUID(), nullable=False),
    sa.Column('bac_si_duyet', sa.UUID(), nullable=True),
    sa.Column('duyet_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ly_do_thay_doi', sa.Text(), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("trang_thai IN ('nhap','da_duyet','da_thay_the')", name='ck_care_plans_trang_thai'),
    sa.ForeignKeyConstraint(['bac_si_duyet'], ['users.ma'], ),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_tao'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('ma_dot', 'phien_ban', name='uq_care_plans_dot_phien_ban')
    )
    op.create_index('uq_care_plans_one_approved', 'care_plans', ['ma_dot'], unique=True, postgresql_where=sa.text("trang_thai = 'da_duyet'"))
    op.create_table('chat_conversations',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_benh_nhan', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=True),
    sa.Column('tieu_de', sa.String(), nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['ma_benh_nhan'], ['patients.ma'], ),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.PrimaryKeyConstraint('ma')
    )
    op.create_table('chat_messages',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_hoi_thoai', sa.UUID(), nullable=False),
    sa.Column('thu_tu', sa.Integer(), nullable=False),
    sa.Column('vai_tro_nguoi_gui', sa.String(), nullable=False),
    sa.Column('noi_dung', sa.Text(), nullable=False),
    sa.Column('intent', sa.String(), nullable=True),
    sa.Column('trang_thai_an_toan', sa.String(), nullable=False),
    sa.Column('cache_layer', sa.String(), nullable=True),
    sa.Column('plan_cache', sa.String(), nullable=True),
    sa.Column('citations', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('guard_result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('do_tre_ms', sa.Integer(), nullable=True),
    sa.Column('ma_ke_hoach_ngu_canh', sa.UUID(), nullable=True),
    sa.Column('ai_trace_id', sa.String(), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("cache_layer IS NULL OR cache_layer IN ('L1','L2','MISS','BO_QUA')", name='ck_chat_messages_cache_layer'),
    sa.CheckConstraint("intent IS NULL OR intent IN ('kien_thuc_chung','ca_nhan_ke_hoach','bao_trieu_chung','khan_cap','ngoai_pham_vi')", name='ck_chat_messages_intent'),
    sa.CheckConstraint("plan_cache IS NULL OR plan_cache IN ('HIT','MISS','BO_QUA')", name='ck_chat_messages_plan_cache'),
    sa.CheckConstraint("trang_thai_an_toan IN ('DUOC_PHEP','CAN_LAM_RO','BI_CHAN','LOI_KIEM_TRA')", name='ck_chat_messages_an_toan'),
    sa.CheckConstraint("vai_tro_nguoi_gui IN ('benh_nhan','tro_ly')", name='ck_chat_messages_vai_tro'),
    sa.ForeignKeyConstraint(['ma_hoi_thoai'], ['chat_conversations.ma'], ),
    sa.ForeignKeyConstraint(['ma_ke_hoach_ngu_canh'], ['care_plans.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('ma_hoi_thoai', 'thu_tu', name='uq_chat_messages_hoi_thoai_thu_tu')
    )
    op.create_table('observations',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=False),
    sa.Column('ma_ke_hoach', sa.UUID(), nullable=True),
    sa.Column('nguoi_gui', sa.UUID(), nullable=False),
    sa.Column('loai', sa.String(), nullable=False),
    sa.Column('nguon', sa.String(), nullable=False),
    sa.Column('du_lieu', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('loi_ke_goc', sa.Text(), nullable=True),
    sa.Column('ma_tin_nhan_goc', sa.UUID(), nullable=True),
    sa.Column('ma_ban_truoc', sa.UUID(), nullable=True),
    sa.Column('ngay_lich', sa.Date(), nullable=True),
    sa.Column('quan_sat_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('khoa_chong_trung', sa.String(), nullable=False),
    sa.Column('ma_bam_noi_dung', sa.String(), nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("loai IN ('checkin','symptom')", name='ck_observations_loai'),
    sa.CheckConstraint("nguon IN ('form','chat')", name='ck_observations_nguon'),
    sa.ForeignKeyConstraint(['ma_ban_truoc'], ['observations.ma'], ),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.ForeignKeyConstraint(['ma_ke_hoach'], ['care_plans.ma'], ),
    sa.ForeignKeyConstraint(['ma_tin_nhan_goc'], ['chat_messages.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_gui'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('ma_ban_truoc'),
    sa.UniqueConstraint('nguoi_gui', 'khoa_chong_trung', name='uq_observations_chong_trung')
    )
    op.create_index('ix_observations_dot_loai_ngay', 'observations', ['ma_dot', 'loai', 'ngay_lich'], unique=False)
    op.create_index('ix_observations_dot_tao_luc', 'observations', ['ma_dot', 'tao_luc'], unique=False)
    op.create_table('medication_logs',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=False),
    sa.Column('ma_ke_hoach', sa.UUID(), nullable=False),
    sa.Column('nguoi_gui', sa.UUID(), nullable=False),
    sa.Column('med_key', sa.String(), nullable=False),
    sa.Column('cach_dung', sa.String(), nullable=False),
    sa.Column('ngay_du_kien', sa.Date(), nullable=True),
    sa.Column('gio_du_kien', sa.String(), nullable=True),
    sa.Column('dung_thuc_te_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ma_observation', sa.UUID(), nullable=True),
    sa.Column('khoa_chong_trung', sa.String(), nullable=False),
    sa.Column('ma_bam_noi_dung', sa.String(), nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("cach_dung IN ('theo_lich','khi_can')", name='ck_medication_logs_cach_dung'),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.ForeignKeyConstraint(['ma_ke_hoach'], ['care_plans.ma'], ),
    sa.ForeignKeyConstraint(['ma_observation'], ['observations.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_gui'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('nguoi_gui', 'khoa_chong_trung', name='uq_medication_logs_chong_trung')
    )
    op.create_index('uq_medication_logs_scheduled', 'medication_logs', ['ma_dot', 'med_key', 'ngay_du_kien', 'gio_du_kien'], unique=True, postgresql_where=sa.text("cach_dung = 'theo_lich'"))
    op.create_table('screening_results',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_observation', sa.UUID(), nullable=False),
    sa.Column('lan_danh_gia', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('rule_version', sa.String(), nullable=False),
    sa.Column('ket_qua', sa.String(), nullable=False),
    sa.Column('ly_do', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('huong_dan_khan', sa.Text(), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("ket_qua IN ('XANH','VANG','DO','CHUA_DU_DU_LIEU')", name='ck_screening_ket_qua'),
    sa.ForeignKeyConstraint(['ma_observation'], ['observations.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('ma_observation', 'lan_danh_gia', name='uq_screening_obs_lan')
    )
    op.create_table('care_cases',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=False),
    sa.Column('loai_viec', sa.String(), nullable=False),
    sa.Column('uu_tien', sa.String(), nullable=False),
    sa.Column('trang_thai', sa.String(), nullable=False),
    sa.Column('khoa_chuyen_ho_tro', sa.String(), nullable=False),
    sa.Column('ma_sang_loc', sa.UUID(), nullable=True),
    sa.Column('ma_tin_nhan', sa.UUID(), nullable=True),
    sa.Column('nguoi_xu_ly_id', sa.UUID(), nullable=True),
    sa.Column('nhan_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('huong_dan_tiep_theo', sa.Text(), nullable=True),
    sa.Column('han_hoan_tat', sa.Date(), nullable=True),
    sa.Column('quyet_dinh_bac_si', sa.Text(), nullable=True),
    sa.Column('bac_si_quyet_dinh_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ma_ke_hoach_moi', sa.UUID(), nullable=True),
    sa.Column('ket_qua_dong', sa.Text(), nullable=True),
    sa.Column('dong_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("loai_viec IN ('canh_bao','yeu_cau_lien_he','ho_tro_cham_soc')", name='ck_care_cases_loai_viec'),
    sa.CheckConstraint("trang_thai IN ('CHO_NHAN','DANG_XU_LY','CHO_BAC_SI','HOAN_TAT','DA_HUY')", name='ck_care_cases_trang_thai'),
    sa.CheckConstraint('num_nonnulls(ma_sang_loc, ma_tin_nhan) <= 1', name='ck_care_cases_one_source'),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.ForeignKeyConstraint(['ma_ke_hoach_moi'], ['care_plans.ma'], ),
    sa.ForeignKeyConstraint(['ma_sang_loc'], ['screening_results.ma'], ),
    sa.ForeignKeyConstraint(['ma_tin_nhan'], ['chat_messages.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_xu_ly_id'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('khoa_chuyen_ho_tro')
    )
    op.create_index('ix_care_cases_open', 'care_cases', ['trang_thai', 'uu_tien'], unique=False, postgresql_where=sa.text("trang_thai <> 'HOAN_TAT'"))
    op.create_table('ai_summaries',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=False),
    sa.Column('ma_ho_so', sa.UUID(), nullable=True),
    sa.Column('muc_dich', sa.String(), nullable=False),
    sa.Column('noi_dung_ai', sa.Text(), nullable=False),
    sa.Column('source_refs', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('nguoi_kiem_tra', sa.UUID(), nullable=True),
    sa.Column('kiem_tra_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('noi_dung_da_kiem_tra', sa.Text(), nullable=True),
    sa.Column('ai_trace_id', sa.String(), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("muc_dich IN ('tom_tat_ho_so','tom_tat_dot')", name='ck_ai_summaries_muc_dich'),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.ForeignKeyConstraint(['ma_ho_so'], ['care_cases.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_kiem_tra'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma')
    )
    op.create_table('care_events',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=False),
    sa.Column('ma_ho_so', sa.UUID(), nullable=True),
    sa.Column('nguoi_thuc_hien', sa.UUID(), nullable=True),
    sa.Column('loai_tac_nhan', sa.String(), nullable=False),
    sa.Column('loai_su_kien', sa.String(), nullable=False),
    sa.Column('chi_tiet', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('ly_do', sa.Text(), nullable=True),
    sa.Column('xay_ra_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("loai_tac_nhan IN ('nguoi_dung','he_thong')", name='ck_care_events_tac_nhan'),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.ForeignKeyConstraint(['ma_ho_so'], ['care_cases.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_thuc_hien'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma')
    )
    op.create_table('notifications',
    sa.Column('ma', sa.UUID(), nullable=False),
    sa.Column('nguoi_nhan', sa.UUID(), nullable=False),
    sa.Column('ma_dot', sa.UUID(), nullable=True),
    sa.Column('ma_ho_so', sa.UUID(), nullable=True),
    sa.Column('loai', sa.String(), nullable=False),
    sa.Column('noi_dung', sa.Text(), nullable=False),
    sa.Column('du_kien_gui', sa.DateTime(timezone=True), nullable=False),
    sa.Column('khoa_chong_trung', sa.String(), nullable=False),
    sa.Column('trang_thai', sa.String(), nullable=False),
    sa.Column('da_doc_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("loai IN ('nhac_thuoc','nhac_theo_doi','ho_so_moi','ket_thuc_dot')", name='ck_notifications_loai'),
    sa.CheckConstraint("trang_thai IN ('CHO_GUI','DA_GUI','DA_HUY')", name='ck_notifications_trang_thai'),
    sa.ForeignKeyConstraint(['ma_dot'], ['care_episodes.ma'], ),
    sa.ForeignKeyConstraint(['ma_ho_so'], ['care_cases.ma'], ),
    sa.ForeignKeyConstraint(['nguoi_nhan'], ['users.ma'], ),
    sa.PrimaryKeyConstraint('ma'),
    sa.UniqueConstraint('khoa_chong_trung')
    )
    op.create_index('ix_notifications_nguoi_nhan_da_doc', 'notifications', ['nguoi_nhan', 'da_doc_luc'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_notifications_nguoi_nhan_da_doc', table_name='notifications')
    op.drop_table('notifications')
    op.drop_table('care_events')
    op.drop_table('ai_summaries')
    op.drop_index('ix_care_cases_open', table_name='care_cases', postgresql_where=sa.text("trang_thai <> 'HOAN_TAT'"))
    op.drop_table('care_cases')
    op.drop_table('screening_results')
    op.drop_index('uq_medication_logs_scheduled', table_name='medication_logs', postgresql_where=sa.text("cach_dung = 'theo_lich'"))
    op.drop_table('medication_logs')
    op.drop_index('ix_observations_dot_tao_luc', table_name='observations')
    op.drop_index('ix_observations_dot_loai_ngay', table_name='observations')
    op.drop_table('observations')
    op.drop_table('chat_messages')
    op.drop_table('chat_conversations')
    op.drop_index('uq_care_plans_one_approved', table_name='care_plans', postgresql_where=sa.text("trang_thai = 'da_duyet'"))
    op.drop_table('care_plans')
    op.drop_index('ix_knowledge_chunk_links_chunk_id', table_name='knowledge_chunk_links')
    op.drop_table('knowledge_chunk_links')
    op.drop_index('uq_care_episodes_open_per_patient', table_name='care_episodes', postgresql_where=sa.text("trang_thai <> 'da_ket_thuc'"))
    op.drop_table('care_episodes')
    op.drop_table('patients')
    op.drop_table('knowledge_documents')
    op.drop_table('users')
    op.drop_index('ix_query_cache_source_snapshot_gin', table_name='query_cache_entries', postgresql_using='gin', postgresql_ops={'source_snapshot': 'jsonb_path_ops'})
    op.drop_index('ix_query_cache_embedding_hnsw', table_name='query_cache_entries', postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.drop_table('query_cache_entries')
    # KHÔNG drop medical_knowledge_chunks: dữ liệu vector thuộc pipeline ingestion.
    op.drop_index('ix_agent_plan_templates_intent', table_name='agent_plan_templates')
    op.drop_index('ix_agent_plan_templates_embedding_hnsw', table_name='agent_plan_templates', postgresql_using='hnsw', postgresql_with={'m': 16, 'ef_construction': 64}, postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.drop_table('agent_plan_templates')
