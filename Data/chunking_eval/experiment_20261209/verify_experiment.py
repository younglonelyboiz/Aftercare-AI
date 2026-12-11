"""Verify experiment artifacts and original input hashes without loading models."""
import hashlib
import json
from pathlib import Path
from build_experiment import blocks, clean_text_in_chunk, preserves_tokens

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent


def read(p):return json.loads(p.read_text())


def main():
    assert preserves_tokens('a a b', 'heading a a overlap b')
    assert not preserves_tokens('a a b', 'a b')
    assert not preserves_tokens('alpha beta', 'beta alpha')
    assert not preserves_tokens('a', 'alpha')
    manifest=read(OUT/'manifest.json')
    for name,digest in manifest['inputs'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    pages={(p['document_tag'],p['pdf_page']):p for tag in ('byt_1851','gina_2023')
           for p in read(ROOT/'Data'/f'page_indexed_{tag}.json')}
    for budget in (400,512):
        chunks=read(OUT/f'structure_{budget}.json')
        assert len({c['chunk_id'] for c in chunks})==len(chunks)
        for c in chunks:
            page=pages[c['doc'],c['pdf_page']]
            assert c['knowledge_store']==page['knowledge_store']
            assert c['safety_tier']==page['safety_tier']
        for key,page in pages.items():
            pool=[c['content'] for c in chunks if (c['doc'],c['pdf_page'])==key]
            assert preserves_tokens(clean_text_in_chunk(page['formatted_markdown']).strip(), ' '.join(pool)),key
            for kind,block in blocks(clean_text_in_chunk(page['formatted_markdown']).strip()):
                if kind=='table': assert any(block in text for text in pool),key
        assert len(read(OUT/f'integrity_{budget}.json'))==99
    detail=read(OUT/'per_query.json')
    report=read(OUT/'comparison.json')
    for path,digest in report['input_hashes'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    for path,digest in report['source_hashes'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    assert manifest['tokenizer_revision']==report['model_revisions']['BAAI/bge-m3']
    assert len(detail)==400,len(detail)
    assert len({(r['case'],r['dataset'],r['mode']) for r in detail})==400
    for name,res in report['results'].items():
        for mode,result in res['modes'].items():
            rows=[r for r in detail if r['dataset']==name and r['mode']==mode]
            assert len(rows)==50
            for th,metrics in result['cover'].items():
                for k,v in metrics.items():
                    assert abs(v-sum(r['metrics'][th][k] for r in rows)/50)<1e-9
    print('PASS: input hashes unchanged; unique IDs; page labels preserved; tables intact; 99 pages per configuration; 400 query/config/mode rows; summary metrics verified.')


if __name__=='__main__':main()
