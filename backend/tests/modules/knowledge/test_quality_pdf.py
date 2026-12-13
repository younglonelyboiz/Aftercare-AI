import pytest

from src.modules.knowledge.ingest.quality_pdf import (
    PdfBlock, PdfPage, child_windows, chunk_pages, repair_missing_prefix, word_coverage,
)


@pytest.mark.parametrize('ocr', ['auto', 'off'])
def test_mixed_pdf_rejects_unreadable_image_page(tmp_path, monkeypatch, ocr):
    pymupdf=pytest.importorskip('pymupdf')
    from src.modules.knowledge.ingest import quality_pdf
    path=tmp_path/'mixed.pdf'
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), 'Native text remains readable.')
        page=doc.new_page()
        pix=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 10, 10), False)
        pix.clear_with(128)
        page.insert_image(pymupdf.Rect(72, 72, 172, 172), pixmap=pix)
        doc.save(path)
    calls=[]

    def unavailable(page):
        calls.append(page.number)
        raise RuntimeError('OCR unavailable')

    monkeypatch.setattr(quality_pdf, 'ocr_words', unavailable)
    with pytest.raises(ValueError, match='Trang 2'):
        quality_pdf.extract_pages(path, ocr=ocr)
    assert calls == ([1] if ocr == 'auto' else [])


def test_native_pdf_survives_unavailable_audit_ocr(tmp_path, monkeypatch):
    pymupdf=pytest.importorskip('pymupdf')
    from src.modules.knowledge.ingest import quality_pdf
    path=tmp_path/'native.pdf'
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), 'Native text remains readable.')
        doc.save(path)

    def unavailable(page):
        raise RuntimeError('OCR unavailable')

    monkeypatch.setattr(quality_pdf, 'ocr_words', unavailable)
    pages,_=quality_pdf.extract_pages(path, ocr='audit')
    assert 'Native text remains readable.' in pages[0].blocks[0].text
    assert 'ocr_unavailable_review' in pages[0].warnings


def test_ocr_only_restores_supported_missing_prefix_and_preserves_doses():
    source='ác định nguyên nhân. Liều 40 mg ngày.'
    words=[{'text':w,'confidence':96} for w in 'Xác định nguyên nhân. Liều 50 mg ngày.'.split()]
    fixed,changes=repair_missing_prefix(source,words)
    assert fixed=='Xác định nguyên nhân. Liều 40 mg ngày.'
    assert len(changes)==1 and changes[0]['before']=='ác'


def test_low_confidence_or_missing_context_does_not_modify_text():
    words=[{'text':w,'confidence':70} for w in 'Xác định nguyên nhân'.split()]
    assert repair_missing_prefix('ác định nguyên nhân',words)==('ác định nguyên nhân',[])
    words=[{'text':'Xác','confidence':96}]
    assert repair_missing_prefix('ác',words)==('ác',[])


def test_ocr_accent_errors_in_neighbors_do_not_replace_native_accents():
    source='để ác định nguyên nhân'
    words=[{'text':w,'confidence':96} for w in 'đê Xác định nguyên nhân'.split()]
    fixed,changes=repair_missing_prefix(source,words)
    assert fixed=='để Xác định nguyên nhân' and len(changes)==1


def test_word_coverage_counts_repeated_words_not_just_set_membership():
    assert word_coverage('thuốc thuốc hen','thuốc hen')==2/3


def test_table_is_preserved_and_page_provenance_is_retained():
    table='| Câu hỏi | Kết quả |\n'+'| Kiểm soát hoạt động | Không |\n'*30
    pages=[PdfPage(15,'',[PdfBlock(table,'table')],['review_table'])]
    chunks=chunk_pages(pages,max_chars=400)
    assert len(chunks)==1 and chunks[0]['content']==table.strip()
    assert chunks[0]['pdf_pages']==[15] and chunks[0]['has_table']
    assert chunks[0]['quality_warnings']==['review_table']


def test_children_cover_tail_and_preserve_parent():
    text=' '.join(f'w{i}' for i in range(240))
    windows=child_windows(text)
    assert windows[-1].endswith('w239')
    assert all(f'w{i}' in ' '.join(windows).split() for i in range(240))
    assert text.endswith('w239')


def test_verified_merge_recovers_missing_table_row():
    from src.modules.knowledge.ingest.verified_docling import merge_page
    native=PdfPage(15,'',[PdfBlock('| Câu hỏi |\n| Giới hạn hoạt động do hen? |','table')])
    merged,warnings,_=merge_page('# Đánh giá\n\n| Câu hỏi |\n| Không có |',native)
    assert 'Giới hạn hoạt động do hen?' in merged
    assert 'native_table_supplement_review' in warnings
    assert 'Không có' in merged


def test_shared_legacy_chunker_recreates_all_192_original_records():
    import json
    from pathlib import Path
    from src.modules.knowledge.ingest.page_chunker import chunk_page_indexed_records
    root=Path(__file__).resolve().parents[4]
    pages=sum([json.loads((root/'Data'/f'page_indexed_{tag}.json').read_text(encoding='utf-8'))
               for tag in ('byt_1851','gina_2023')],[])
    expected=json.loads((root/'Data/rag_chunks_with_page_index.json').read_text(encoding='utf-8'))
    assert chunk_page_indexed_records(pages)==expected


def test_upload_adapter_preserves_provenance_and_defaults_to_page_chunking(monkeypatch):
    from src.modules.knowledge.ingest import extract,verified_docling
    sample={'content':'Nội dung được đọc.','section_title':'','pdf_page':15,'has_table':True,
            'pdf_pages':[15],'extraction_method':'docling_native_verified',
            'quality_warnings':['native_table_replacement:1'],'ocr_corrections':[]}
    monkeypatch.setenv('KNOWLEDGE_PDF_EXTRACTOR','verified_docling')
    monkeypatch.setattr(verified_docling,'extract_verified',lambda *a,**k:([sample],{'source_sha256':'abc'},[]))
    raw=extract.extract_chunks('unused.pdf')
    assert raw[0].source_meta['source_sha256']=='abc'
    assert raw[0].source_meta['quality_warnings']==['native_table_replacement:1']
    monkeypatch.delenv('KNOWLEDGE_PDF_EXTRACTOR')   # mặc định: verified_docling (chia theo trang)
    assert extract.extract_chunks('unused.pdf')[0].source_meta['source_sha256']=='abc'
    monkeypatch.setenv('KNOWLEDGE_PDF_EXTRACTOR','docling')   # HybridChunker vẫn chọn được
    monkeypatch.setattr(extract,'_extract_docling_chunks',lambda path:['original'])
    assert extract.extract_chunks('unused.pdf')==['original']


def test_real_pdf_table_preserves_fourth_checklist_item(tmp_path):
    import pytest
    pymupdf=pytest.importorskip('pymupdf')
    from pathlib import Path
    from src.modules.knowledge.ingest.quality_pdf import extract_pages
    root=Path(__file__).resolve().parents[4]
    source=pymupdf.open(next((root/'Data/raw').glob('H*ng-d*n*.pdf')))  # BYT 1851
    sample=pymupdf.open()
    sample.insert_pdf(source,from_page=14,to_page=14)
    path=tmp_path/'table.pdf'
    sample.save(path)
    pages,manifest=extract_pages(path,ocr='off')
    text=' '.join(' '.join(b.text for b in pages[0].blocks).split())  # xuống dòng trong ô bảng không tính là mất chữ
    assert 'Giới hạn bất kỳ hoạt động nào do hen?' in text
    assert manifest['source_pages']==1


def test_table_disagreement_preserves_both_readers():
    from src.modules.knowledge.ingest.verified_docling import merge_page
    native=PdfPage(1,'',[PdfBlock('| Drug | Dose |\n| A | 10 mg |','table')])
    text,warnings,_=merge_page('| Drug | Dose |\n| A | 20 mg |\n| B | 30 mg |',native)
    assert all(s in text for s in ('10 mg','20 mg','30 mg')) and warnings


def test_short_native_only_pages_survive_without_unverified_lexical_repair():
    from src.modules.knowledge.ingest.verified_docling import chunks_from_pages
    pages=[PdfPage(2,'',[PdfBlock('Cần em xét ngay.','text')])]
    chunks,records=chunks_from_pages([],pages)
    assert chunks[0]['content']=='Cần em xét ngay.'
    assert chunks[0]['pdf_page']==2


def test_ocr_evidence_in_supplement_is_retained():
    from src.modules.knowledge.ingest.verified_docling import merge_page
    native=PdfPage(1,'',[PdfBlock('| Xác định nguyên nhân |','table')],
                   corrections=[{'before':'ác','after':'Xác','confidence':96}])
    text,_,corrections=merge_page('| ác định nguyên nhân |',native)
    assert 'Xác' in text and corrections[0]['scope']=='native_supplement'


def test_admin_http_response_keeps_quality_evidence(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.modules.knowledge import router as routes
    app=FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_ctx]=lambda:object()
    app.dependency_overrides[routes.get_db]=lambda:object()
    sample={'chunk_id':'test','content':'Nội dung','pdf_pages':[15],
            'quality_warnings':['native_table_supplement_review'],
            'ocr_corrections':[{'before':'ác','after':'Xác'}]}
    monkeypatch.setattr(routes.service,'document_chunks',lambda *args:[sample])
    with TestClient(app) as client:
        response=client.get('/admin/knowledge/documents/00000000-0000-0000-0000-000000000001/chunks')
    assert response.status_code==200
    assert all(response.json()[0][key]==sample[key] for key in ('pdf_pages','quality_warnings','ocr_corrections'))


def test_single_ocr_correction_survives_high_coverage_merge():
    from src.modules.knowledge.ingest.verified_docling import merge_page
    suffix=' '.join('token'+str(i) for i in range(100))
    native=PdfPage(1,'',[PdfBlock('Xác định nguyên nhân '+suffix)],
                   corrections=[{'before':'ác','after':'Xác'}])
    text,_,changes=merge_page('ác định nguyên nhân '+suffix,native)
    assert 'Xác định nguyên nhân' in text and changes
