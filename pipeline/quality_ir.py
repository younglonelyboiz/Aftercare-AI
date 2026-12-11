"""Reproducible PDF -> pages -> chunks artifact builder, without database writes.

python -m pipeline.quality_ir --config config.json --output /path/to/new-directory
Config: {documents: [{pdf, tag, name, critical_pages: [], warning_pages: []}]}.
"""
from dataclasses import asdict
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from src.modules.knowledge.ingest.quality_pdf import extract_pages,chunk_pages
from src.modules.knowledge.ingest.labeler import label_page


def build(config: dict, output: Path, *, ocr='auto', max_chars=1400,strategy='native'):
    if output.exists() and any(output.iterdir()):
        raise FileExistsError('Use an empty output directory; existing artifacts are never overwritten.')
    output.mkdir(parents=True,exist_ok=True)
    chunks=[]; manifest={'config':config,'ocr':ocr,'max_chars':1200 if strategy=='verified_docling' else max_chars,'strategy':strategy,'documents':[]}
    for item in config['documents']:
        path=Path(item['pdf'])
        if not path.is_absolute():path=ROOT/path
        print('Extracting',path.name,flush=True)
        tag=item['tag']
        if not tag or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in tag):
            raise ValueError('Invalid document tag')
        if strategy=='verified_docling':
            from src.modules.knowledge.ingest.verified_docling import extract_verified
            made,info,records=extract_verified(path,ocr=ocr)
            (output/f'{tag}_pages.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
            warning_pages={c['pdf_page'] for c in made if c['quality_warnings']}
            correction_pages={c['pdf_page']:c['ocr_corrections'] for c in made}
            correction_count=sum(len(c) for c in correction_pages.values())
        elif strategy=='native':
            pages,info=extract_pages(path,ocr=ocr)
            made=chunk_pages(pages,max_chars=max_chars)
            (output/f'{tag}_pages.json').write_text(json.dumps([asdict(p) for p in pages],ensure_ascii=False,indent=2))
            warning_pages={p.pdf_page for p in pages if p.warnings}
            correction_count=sum(len(p.corrections) for p in pages)
        else:
            raise ValueError('Unknown strategy')
        critical=set(item.get('critical_pages',[]));warning=set(item.get('warning_pages',[]))
        for i,c in enumerate(made,1):
            c.update(chunk_id=f"QIR-{tag}-{info['source_sha256'][:8]}-{i:04d}",
                     doc=tag,document_name=item.get('name',tag),
                     **label_page(c['pdf_page'],critical,warning),source_sha256=info['source_sha256'])
            c['citation']=f"{c['document_name']}, PDF Trang {c['pdf_page']}"
            chunks.append(c)
        manifest['documents'].append(info|{'tag':tag,'pages_with_warnings':len(warning_pages),
                                          'ocr_corrections':correction_count})
        print(tag,'pages',info['processed_pages'],'warnings',len(warning_pages),flush=True)
    (output/'chunks.json').write_text(json.dumps(chunks,ensure_ascii=False,indent=2))
    manifest['chunks']=len(chunks)
    manifest['chunks_sha256']=hashlib.sha256((output/'chunks.json').read_bytes()).hexdigest()
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    print('Saved',len(chunks),'chunks to',output,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--config',required=True,type=Path)
    ap.add_argument('--output',required=True,type=Path)
    ap.add_argument('--ocr',choices=['off','auto','audit'],default='auto')
    ap.add_argument('--max-chars',type=int,default=1400)
    ap.add_argument('--strategy',choices=['native','verified_docling'],default='native')
    args=ap.parse_args()
    build(json.loads(args.config.read_text()),args.output,ocr=args.ocr,max_chars=args.max_chars,strategy=args.strategy)
