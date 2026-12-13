"""Independent PDF text diagnostic; lexical coverage is not semantic correctness."""
import hashlib
import json
import re
import sys
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'backend'))
from src.modules.knowledge.ingest.cleaner import clean_vietnamese_text


def norm(t):
    return re.sub(r'\s+',' ',clean_vietnamese_text(t)).strip().lower()


def grams(t):
    words=re.findall(r'\w+',norm(t))
    return set(zip(words,words[1:]))


def main():
    source=[]
    pdfs={'byt_1851':list((ROOT/'Data/raw').glob('*.pdf')),
          'gina_2023':list((ROOT/'Data').glob('GINA-2023*.pdf'))}
    for tag,paths in pdfs.items():
        assert len(paths)==1, 'Choose a PDF explicitly when multiple files exist'
        path=paths[0]
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        pdf=pdfium.PdfDocument(path)
        for i,page in enumerate(pdf):
            source.append({'doc':tag,'pdf_page':i+1,'text':page.get_textpage().get_text_range(),
                           'source':str(path.relative_to(ROOT)),'sha256':digest})
            if (tag,i+1) in [('byt_1851',15),('byt_1851',42),('gina_2023',45)]:
                page.render(scale=1.4).to_pil().save(OUT/f'{tag}_p{i+1}.png')
    old=json.loads((ROOT/'Data/rag_chunks_with_page_index.json').read_text())
    new=json.loads((ROOT/'Data/chunking_eval/docling_chunks.json').read_text())
    report={'warning':'PDFium is an independent diagnostic reference, not perfect gold. Lexical coverage is not clinical correctness.',
            'documents':{},'confirmed_examples':[]}
    for doc in pdfs:
        raw=' '.join(x['text'] for x in source if x['doc']==doc)
        a=' '.join(x['content'] for x in old if x['metadata']['document_tag']==doc)
        b=' '.join(x['content'] for x in new if x['doc'].lower()==doc)
        rg=grams(raw)
        report['documents'][doc]={'pdf_pages':sum(x['doc']==doc for x in source),
            'source_bigram_types':len(rg),'old_bigram_coverage':len(grams(a)&rg)/len(rg),
            'docling_bigram_coverage':len(grams(b)&rg)/len(rg),
            'private_use_chars_old':sum(0xE000<=ord(c)<=0xF8FF for c in a),
            'private_use_chars_docling':sum(0xE000<=ord(c)<=0xF8FF for c in b)}
        if doc=='byt_1851':
            phrase='Giới hạn bất kỳ hoạt động nào do hen?'
            rawpage=next(x['text'] for x in source if x['doc']==doc and x['pdf_page']==15)
            record={'doc':doc,'pdf_page':15,'phrase':phrase,
                'in_pdfium_page':norm(phrase) in norm(rawpage),
                'in_old_corpus':norm(phrase) in norm(a),'in_docling_corpus':norm(phrase) in norm(b),
                'visual_check':'Confirmed against rendered byt_1851_p15.png; fourth checklist item exists in PDF.'}
            assert record['in_pdfium_page'] and not record['in_old_corpus'] and not record['in_docling_corpus']
            report['confirmed_examples'].append(record)
            raw42=next(x['text'] for x in source if x['doc']==doc and x['pdf_page']==42)
            report['confirmed_examples'].append({'doc':doc,'pdf_page':42,
                'visual_text':'Xác định nguyên nhân đợt cấp',
                'extracted_fragment':'ác định nguyên nhân đợt cấp',
                'fragment_in_pdfium':norm('ác định nguyên nhân đợt cấp') in norm(raw42),
                'complete_phrase_in_pdfium':norm('Xác định nguyên nhân đợt cấp') in norm(raw42),
                'complete_phrase_in_old':norm('Xác định nguyên nhân đợt cấp') in norm(a),
                'complete_phrase_in_docling':norm('Xác định nguyên nhân đợt cấp') in norm(b),
                'visual_check':'Rendered byt_1851_p42.png shows the X; extracted text lacks it. Text-layer extraction issue, not a chunk boundary.'})
    for name,obj in [('pdf_text.json',source),('extraction_audit.json',report)]:
        (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
