"""Nạp PDF: làm sạch tiếng Việt, gán kho theo dải trang, dựng dòng chunk (không cần Docling / model)."""
from uuid import UUID

import pytest

from src.modules.knowledge.ingest.cleaner import clean_vietnamese_text
from src.modules.knowledge.ingest.extract import RawChunk
from src.modules.knowledge.ingest.labeler import CRITICAL, HIGH_RISK, KHO_1, KHO_2, STANDARD, label_page, parse_pages
from src.modules.knowledge.ingest.pipeline import build_rows, slug


def test_cleaner_fixes_split_words_and_old_font():
    assert clean_vietnamese_text("hen phế quả n ngườ i lớ n, thuố c") == "hen phế quản người lớn, thuốc"
    assert clean_vietnamese_text("Ƣu tiên hƣớng dẫn") == "Ưu tiên hướng dẫn"


def test_cleaner_keeps_separate_words():
    assert clean_vietnamese_text("có y tá và u xơ") == "có y tá và u xơ"


def test_parse_pages():
    assert parse_pages("38-40, 49; 2") == {2, 38, 39, 40, 49}
    assert parse_pages("") == set()
    with pytest.raises(ValueError):
        parse_pages("38-a")
    with pytest.raises(ValueError):
        parse_pages("46-38")


def test_label_by_page():
    assert label_page(40, {38, 39, 40}, {49}) == {"knowledge_store": KHO_1, "safety_tier": CRITICAL}
    assert label_page(49, {38, 39, 40}, {49}) == {"knowledge_store": KHO_1, "safety_tier": HIGH_RISK}
    assert label_page(10, {38, 39, 40}, {49}) == {"knowledge_store": KHO_2, "safety_tier": STANDARD}
    assert label_page(None, set(), set())["knowledge_store"] == KHO_2


def test_slug():
    assert slug("Bộ Y tế - Quyết định 1851/QĐ-BYT") == "bo_y_te_quyet_dinh_1851_qd_byt"


def test_build_rows_ids_labels_and_vectors():
    ma = UUID("12345678-0000-0000-0000-000000000000")
    raw = [RawChunk("Gọi cấp cứu 115 khi lơ mơ, tím tái và không nói được.", "Dấu hiệu nguy hiểm", 42, False,
                    ["Xử trí", "Dấu hiệu nguy hiểm"]),
           RawChunk("Súc miệng sau khi hít ICS để tránh nấm miệng và khàn tiếng.", "Kỹ thuật hít", 10, False)]
    rows = build_rows(raw, ma, "BYT 1851", "Bộ Y tế 1851", "2026", lambda texts: [[0.1] * 1024 for _ in texts],
                      critical_pages={42})
    assert [r["chunk_id"] for r in rows] == ["CHK-12345678-P042-001", "CHK-12345678-P010-002"]
    assert rows[0]["knowledge_store"] == KHO_1 and rows[1]["knowledge_store"] == KHO_2
    assert rows[0]["citation"] == "Bộ Y tế 1851, PDF Trang 42" and rows[0]["page_index"] == 41
    assert rows[0]["meta"]["phien_ban"] == "2026"
    assert len(rows[0]["embedding"]) == 1024 and all(len(r["chunk_id"]) <= 64 for r in rows)


def test_build_rows_rejects_partial_or_invalid_embeddings():
    raw=[RawChunk('Nội dung cần bảo toàn.','',1,False)]
    args=(raw,UUID('12345678-0000-0000-0000-000000000000'),'test','test','v1')
    with pytest.raises(ValueError,match='count'):
        build_rows(*args,lambda texts:[])
    with pytest.raises(ValueError,match='1024 finite'):
        build_rows(*args,lambda texts:[[float('nan')]*1024])


def test_build_rows_preserves_extraction_audit_without_overriding_labels():
    raw=[RawChunk('Nội dung nguồn.','',15,True,[],
                  {'pdf_pages':[15],'quality_warnings':['review_table'],'knowledge_store':'untrusted'})]
    rows=build_rows(raw,UUID('12345678-0000-0000-0000-000000000000'),'test','test','v1',
                    lambda texts:[[0.1]*1024])
    assert rows[0]['meta']['pdf_pages']==[15]
    assert rows[0]['meta']['quality_warnings']==['review_table']
    assert rows[0]['knowledge_store']==KHO_2
