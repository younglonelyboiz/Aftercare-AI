"""Docling page layout, independently verified table text, legacy page chunking.

Native extraction is an independent check, not an infallible source. Every
replacement/correction remains in metadata for review; no evaluation labels.
"""
from dataclasses import asdict
import re
from .quality_pdf import extract_pages,normalize,word_coverage
from .page_chunker import chunk_page_indexed_records


def merge_page(markdown,native):
    warnings=list(native.warnings)
    # Independent readers can disagree; neither is authoritative. Retain the
    # original Docling text and supplement native evidence rather than replacing
    # a table on the basis of a one-way word-coverage heuristic.
    supplements=[]
    applied=[]
    for block in native.blocks:
        corrected_block=any(re.search(r'(?<!\w)'+re.escape(c['after'])+r'(?!\w)',block.text)
                            for c in native.corrections)
        if block.text.strip() and (word_coverage(block.text,markdown)<0.98 or
                                   (corrected_block and block.text not in markdown)):
            supplements.append(block.text)
            warnings.append('native_'+block.kind+'_supplement_review')
            for correction in native.corrections:
                if re.search(r'(?<!\w)'+re.escape(correction['after'])+r'(?!\w)',block.text):
                    evidence={**correction,'scope':'native_supplement'}
                    if evidence not in applied:applied.append(evidence)
    if supplements:
        markdown+='\n\n'+'\n\n'.join(supplements)
    return normalize(markdown),warnings,applied


def chunks_from_pages(markdown_pages,native_pages):
    natives={p.pdf_page:p for p in native_pages}
    records=[];audit={}
    markdown_by_page={p['pdf_page']:p['markdown'] for p in markdown_pages}
    for number in sorted(set(markdown_by_page)|set(natives)):
        md=markdown_by_page.get(number,'')
        native=natives.get(number)
        if native:
            text,warnings,corrections=merge_page(md,native)
        else:
            text,warnings,corrections=normalize(md),[],[]
        headings=re.findall(r'(?m)^#+\s+(.+)$',text)
        record={'formatted_markdown':text,'pdf_page':number,'page_index':number-1,
                'document_tag':'upload','document':'Uploaded PDF','headings':headings,
                'has_tables':bool(re.search(r'(?m)^\|',text)),
                'original_docling_markdown':md,'native_evidence':asdict(native) if native else None}
        records.append(record)
        audit[number]={'pdf_pages':[number],'quality_warnings':warnings,'ocr_corrections':corrections,
                       'extraction_method':'docling_native_verified'}
    out=[]
    for c in chunk_page_indexed_records(records,min_chunk_chars=1,repair_legacy_text=False):
        meta=c['metadata'];number=meta['pdf_page']
        out.append({'content':c['content'],'section_title':meta['section_title'],'pdf_page':number,
                    'has_table':meta['has_table'],**audit[number]})
    return out,records


def extract_verified(path,ocr='auto'):
    from .extract import _get_converter
    native,manifest=extract_pages(path,ocr=ocr)
    doc=_get_converter().convert(path).document
    pages=[{'pdf_page':number,'markdown':doc.export_to_markdown(page_no=number)} for number in sorted(doc.pages)]
    chunks,records=chunks_from_pages(pages,native)
    manifest['strategy']='docling_native_verified'
    return chunks,manifest,records
