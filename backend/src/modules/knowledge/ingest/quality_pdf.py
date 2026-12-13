"""Auditable native PDF extraction with conservative, optional Vietnamese OCR.

No gold labels, document-specific page rules or LLM calls. Text-layer extraction
and OCR are fallible: retain source text, corrections and warnings for inspection.
"""
from __future__ import annotations

from collections import Counter
import csv
from dataclasses import dataclass, field
import difflib
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata
import sys

from .cleaner import clean_vietnamese_text


@dataclass
class PdfBlock:
    text: str
    kind: str = "paragraph"
    bbox: list[float] = field(default_factory=list)


@dataclass
class PdfPage:
    pdf_page: int
    native_text: str
    blocks: list[PdfBlock]
    warnings: list[str] = field(default_factory=list)
    corrections: list[dict] = field(default_factory=list)
    extraction_method: str = "pymupdf_native_tables"


def normalize(text: str) -> str:
    # These are glyph mappings, not guessed clinical words or numbers.
    text = text.replace('\uf02d', '-').replace('\ufffe', '')
    return clean_vietnamese_text(text)


def flatten(text: str) -> str:
    return re.sub(r'\s+', ' ', normalize(text)).strip()


def word_coverage(source: str, candidate: str) -> float:
    a=Counter(re.findall(r'\w+',normalize(source).lower()))
    b=Counter(re.findall(r'\w+',normalize(candidate).lower()))
    return sum((a & b).values()) / max(1,sum(a.values()))


def ocr_words(page, binary: str | None = None) -> list[dict]:
    binary=binary or os.getenv('TESSERACT_CMD') or shutil.which('tesseract')
    env=os.environ.copy()
    local=Path(sys.prefix)/'ocr-runtime'
    if not binary and (local/'usr/bin/tesseract').exists():
        binary=str(local/'usr/bin/tesseract')
        env['LD_LIBRARY_PATH']=str(local/'usr/lib/x86_64-linux-gnu')+(':'+env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
        env['TESSDATA_PREFIX']=str(local/'usr/share/tesseract-ocr/4.00/tessdata')
    if not binary:
        raise RuntimeError('OCR tiếng Việt cần tesseract và dữ liệu vie+eng; chưa tìm thấy executable.')
    with tempfile.TemporaryDirectory(prefix='aftercare-ocr-') as temp:
        image=Path(temp)/'page.png'
        page.get_pixmap(dpi=240).save(str(image))
        result=subprocess.run([binary,str(image),'stdout','-l','vie+eng','--psm','3','tsv'],
                              check=True,capture_output=True,text=True,timeout=120,env=env)
    return [dict(text=r['text'],confidence=float(r['conf']))
            for r in csv.DictReader(io.StringIO(result.stdout),delimiter='\t')
            if r.get('text','').strip() and float(r['conf'])>=0]


def repair_missing_prefix(text: str, words: list[dict]) -> tuple[str,list[dict]]:
    """Only restore one missing initial alphabetic glyph, with matching context.

    Never change digits, units, punctuation or arbitrary wording. OCR text is not
    substituted wholesale. Every accepted correction is recorded.
    """
    spans=list(re.finditer(r'\w+',text))
    source=[m.group() for m in spans]
    target=[]
    confidence=[]
    for item in words:
        for token in re.findall(r'\w+',item['text']):
            target.append(token)
            confidence.append(item['confidence'])
    changes=[]
    def align_word(word):
        return ''.join(c for c in unicodedata.normalize('NFD',word.lower().replace('đ','d'))
                       if unicodedata.category(c)!='Mn')
    source_align=[align_word(w) for w in source]
    target_align=[align_word(w) for w in target]
    matcher=difflib.SequenceMatcher(None,source_align,target_align,autojunk=False)
    for tag,a,b,c,d in matcher.get_opcodes():
        if tag!='replace' or b-a!=1 or d-c!=1:
            continue
        before,after=source[a],target[c]
        if not (before.isalpha() and after.isalpha() and len(before)>=2 and
                len(after)==len(before)+1 and after[1:]==before and confidence[c]>=90):
            continue
        # At least two immediate following lexical tokens must agree.
        if source_align[b:b+2]!=target_align[d:d+2] or len(source[b:b+2])<2:
            continue
        changes.append({'start':spans[a].start(),'end':spans[a].end(),
                        'before':before,'after':after,'ocr_confidence':confidence[c]})
    for change in reversed(changes):
        text=text[:change['start']]+change['after']+text[change['end']:]
    return text,changes


def table_text(table) -> str:
    rows=table.extract()
    # Preserve all cells; merged cells remain blank, avoiding artificial repeats.
    return '\n'.join('| '+' | '.join(flatten(c or '').replace('|','／') for c in row)+' |'
                     for row in rows)


def extract_pages(path: str | Path, *, ocr: str = 'auto') -> tuple[list[PdfPage],dict]:
    if ocr not in ('off','auto','audit'):
        raise ValueError('ocr must be off, auto or audit')
    import pymupdf

    path=Path(path)
    pages=[]
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError('PDF có mật khẩu; cần bản đã mở khóa để nhập tài liệu.')
        for number,page in enumerate(doc,1):
            native=normalize(page.get_text('text',sort=False))
            warnings=[]
            tables=list(page.find_tables().tables)
            blocks=[]
            for block in page.get_text('blocks',sort=True):
                if block[6]!=0:
                    continue
                rect=pymupdf.Rect(block[:4])
                if any((rect & pymupdf.Rect(t.bbox)).get_area()>=0.98*max(rect.get_area(),1)
                       for t in tables):
                    continue
                text=normalize(block[4])
                if text.strip():
                    blocks.append(PdfBlock(flatten(text),'paragraph',list(block[:4])))
            for table in tables:
                blocks.append(PdfBlock(table_text(table),'table',list(table.bbox)))
            blocks.sort(key=lambda b:(round(b.bbox[1],1),b.bbox[0]))
            combined='\n\n'.join(b.text for b in blocks)
            coverage=word_coverage(native,combined)
            if native.strip() and coverage<0.98:
                # Retain recoverable text rather than silently dropping table cells.
                warnings.append(f'layout_text_coverage={coverage:.3f}; retained_native_text')
                blocks=[PdfBlock(native,'native_fallback',[])]
            corrections=[]
            suspicious=bool(re.search(r'[\ue000-\uf8ff\ufffd]',native))
            # Missing uppercase X is a known text-layer failure; trigger OCR,
            # never use these lexical cues as a replacement dictionary.
            suspicious |= bool(re.search(r'(?im)(?:^|\n)\s*[-+•]?\s*(?:ác định|em xét|ử trí)\b',native))
            scanned=len(re.findall(r'\w',native))<20 and bool(page.get_images())
            if suspicious:
                warnings.append('suspicious_text_layer')
            run_ocr=ocr=='audit' or (ocr=='auto' and (suspicious or scanned))
            method='pymupdf_native_tables'
            words=None
            if run_ocr:
                try:
                    words=ocr_words(page)
                except RuntimeError as exc:
                    if scanned:
                        raise ValueError(f'Trang {number} có ảnh nhưng không đọc được OCR; kiểm tra OCR tiếng Việt.') from exc
                    # Giữ lớp chữ gốc khi chỉ bước đối chiếu OCR không khả dụng.
                    warnings.append('ocr_unavailable_review')
            if words is not None:
                if scanned:
                    text=' '.join(w['text'] for w in words)
                    if len(text.strip())<20:
                        raise ValueError(f'Không đọc được trang {number}, kể cả sau OCR.')
                    blocks=[PdfBlock(normalize(text),'ocr_page',[])]
                    warnings.append('ocr_page_requires_review')
                    method='tesseract_vie_eng'
                else:
                    for block in blocks:
                        block.text,changes=repair_missing_prefix(block.text,words)
                        corrections.extend(changes)
                    if corrections:
                        warnings.append('ocr_prefix_corrections_require_review')
                        method+='__ocr_prefix_verified'
            elif scanned and not run_ocr:
                raise ValueError(f'Trang {number} có ảnh nhưng không có text; bật OCR tiếng Việt.')
            if blocks:
                pages.append(PdfPage(number,native,blocks,warnings,corrections,method))
    if not pages:
        raise ValueError('Không trích xuất được nội dung PDF.')
    return pages,{'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                  'extractor':'pymupdf','version':pymupdf.VersionBind,'ocr_mode':ocr,
                  'source_pages':len(doc) if not doc.is_closed else number,
                  'processed_pages':len(pages)}


def chunk_pages(pages: list[PdfPage], *, max_chars: int = 1400, overlap_chars: int = 180) -> list[dict]:
    """Page-bound parents, whole sentences/rows, small overlap, no orphan headings."""
    if max_chars<200 or not 0<=overlap_chars<max_chars:
        raise ValueError('Invalid chunk budget/overlap')
    out=[]
    for page in pages:
        parts=[]
        kinds=[]
        def emit():
            if not parts:return
            text='\n\n'.join(parts).strip()
            out.append({'content':text,'pdf_page':page.pdf_page,'pdf_pages':[page.pdf_page],
                        'section_title':'','has_table':'table' in kinds,
                        'quality_warnings':list(page.warnings),'extraction_method':page.extraction_method,
                        'ocr_corrections':list(page.corrections)})
        for block in page.blocks:
            # Keep tables as a unit. Large tables are searchable through child
            # windows; parent remains intact for citation and evidence context.
            units=[block.text] if block.kind=='table' else re.split(r'(?<=[.;!?])\s+(?=[A-ZÀ-Ỹ\-+•])',block.text)
            for unit in units:
                if parts and len('\n\n'.join(parts+[unit]))>max_chars:
                    last=parts[-1]
                    emit()
                    parts=[];kinds=[]
                    if block.kind!='table' and len(last)<=overlap_chars:
                        parts=[last];kinds=['overlap']
                parts.append(unit);kinds.append(block.kind)
                if block.kind=='table':
                    emit();parts=[];kinds=[]
        emit()
    return out


def child_windows(text: str, *, words_per_window: int=100, overlap: int=25) -> list[str]:
    """Index-only views: never replace or truncate the returned parent text."""
    if words_per_window<=0 or not 0<=overlap<words_per_window:
        raise ValueError('Invalid child window configuration')
    words=text.split()
    if len(words)<=words_per_window:return [text]
    out=[]
    for start in range(0,len(words),words_per_window-overlap):
        out.append(' '.join(words[start:start+words_per_window]))
        if start+words_per_window>=len(words):break
    return out
