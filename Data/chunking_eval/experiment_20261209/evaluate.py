"""Exploratory comparison using existing, biased COVER labels; not a clinical validation.
Run with HF_HUB_OFFLINE=1 ../venv/bin/python .../evaluate.py. No database access.
"""
import gc
import hashlib
import importlib.metadata
import json
import os
import re
import sys
import time
from pathlib import Path

os.environ.setdefault('HF_HUB_OFFLINE', '1')
os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
import numpy as np
import torch
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer, CrossEncoder
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'backend'))
from src.modules.knowledge.query_router import QueryRouter


def read(path):
    return json.loads(path.read_text())


def save(name, obj):
    (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))


def grams(text):
    w = re.findall(r'\w+', text.lower())
    return set(f'{a}_{b}' for a,b in zip(w,w[1:]))


def tokens(text):
    w = re.findall(r'\w+', text.lower())
    return w+[f'{a}_{b}' for a,b in zip(w,w[1:])]


def datasets():
    old = [dict(chunk_id=c['chunk_id'],content=c['content'],
                **{k:c['metadata'].get(k,'') for k in ('section_title','knowledge_store','pdf_page')},
                doc=c['metadata']['document_tag'])
           for c in read(ROOT/'Data/rag_chunks_with_page_index.json')]
    page_map = {(p['document_tag'],p['pdf_page']):p for tag in ('byt_1851','gina_2023')
                for p in read(ROOT/'Data'/f'page_indexed_{tag}.json')}
    docling = read(ROOT/'Data/chunking_eval/docling_chunks.json')
    for c in docling:
        c['doc'] = c['doc'].lower()
        c['knowledge_store'] = page_map[(c['doc'],c['pdf_page'])]['knowledge_store']
    return {'old_192':old, 'docling_400':docling,
            'structure_400':read(OUT/'structure_400.json'),
            'structure_512':read(OUT/'structure_512.json')}


def stats(values):
    return {'mean':float(np.mean(values)), 'p50':float(np.median(values)),
            'p95':float(np.percentile(values,95))}


def main():
    torch.set_num_threads(4)
    data = datasets()
    gold = read(ROOT/'Data/golden_dataset_v2.json')
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model_paths = {name: snapshot_download(name, local_files_only=True)
                   for name in ('BAAI/bge-m3','BAAI/bge-reranker-v2-m3')}
    kw = {'torch_dtype':torch.float16} if device == 'cuda' else {}
    report = {'label_warning':'COVER proxy derived from old chunk IDs; not independent ground truth',
              'docling_routing_warning':'labels inherited from first page only; multi-page provenance unavailable',
              'device':device,'gpu':torch.cuda.get_device_name(0) if device=='cuda' else None,
              'versions':{p:importlib.metadata.version(p) for p in ['torch','transformers','sentence-transformers','rank-bm25']},
              'model_revisions':{name:Path(path).name for name,path in model_paths.items()},
              'source_hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in [Path(__file__),OUT/'build_experiment.py',OUT/'audit_extraction.py',
                            ROOT/'pipeline/chunker.py',ROOT/'backend/src/modules/knowledge/query_router.py',
                            ROOT/'backend/src/modules/knowledge/ingest/cleaner.py']},
              'config':{'dense_top':15,'bm25_top':15,'rrf_k':60,'rerank_candidates':15,
                        'rerank_batch':4,'embedding_max_length':1024,'seed':42,
                        'latency':'query encode + in-memory retrieval + rerank, warm models, no SQL/network/approval filtering'},
              'results':{},'paired_bootstrap':{}}
    print('Loading embedder',device,flush=True)
    emb = SentenceTransformer(model_paths['BAAI/bge-m3'],device=device,model_kwargs=kw,local_files_only=True)
    emb.max_seq_length = 1024
    emb.encode('khởi động',normalize_embeddings=True)
    query_vectors, query_ms = [], []
    for g in gold:
        t=time.perf_counter()
        query_vectors.append(emb.encode(g['patient_query'],normalize_embeddings=True))
        query_ms.append((time.perf_counter()-t)*1000)
    qv=np.array(query_vectors)
    matrices={}
    for name,chunks in data.items():
        print('Embedding',name,len(chunks),flush=True)
        texts=[c['content'] for c in chunks]
        matrices[name]=emb.encode(texts,batch_size=4,normalize_embeddings=True,show_progress_bar=False)
    del emb
    gc.collect()
    if device=='cuda': torch.cuda.empty_cache()
    print('Loading reranker',flush=True)
    rr=CrossEncoder(model_paths['BAAI/bge-reranker-v2-m3'],device=device,model_kwargs=kw,local_files_only=True)
    rr.predict([['hen','triệu chứng hen']]*4,batch_size=4)
    old_by_id={c['chunk_id']:c['content'] for c in data['old_192']}
    gold_grams=[set().union(*(grams(old_by_id[cid]) for cid in g['ground_truth_chunk_ids'])) for g in gold]
    detail=[]
    # Interleave configurations for each query to reduce order/thermal bias.
    prepared={}
    for name,chunks in data.items():
        cg=[grams(c['content']) for c in chunks]
        groups={}
        for store in ['ALL']+sorted({c['knowledge_store'] for c in chunks}):
            ids=[i for i,c in enumerate(chunks) if store=='ALL' or c['knowledge_store']==store]
            groups[store]=(ids,BM25Okapi([tokens(chunks[i]['content']+' '+chunks[i]['section_title']) for i in ids]))
        prepared[name]=(cg,groups)
    rng=np.random.default_rng(42)
    for qi,g in enumerate(gold):
        names=list(data)
        rng.shuffle(names)
        for name in names:
            chunks=data[name]
            cg,groups=prepared[name]
            for mode in ('all','router'):
                store='ALL' if mode=='all' else QueryRouter.route_query_store(g['patient_query'])
                ids,bm=groups[store]
                t=time.perf_counter()
                d_scores=matrices[name][ids]@qv[qi]
                dense=[ids[i] for i in np.argsort(-d_scores,kind='stable')[:15]]
                b_scores=bm.get_scores(tokens(g['patient_query']))
                sparse=[ids[i] for i in np.argsort(-b_scores,kind='stable')[:15] if b_scores[i]>0]
                fused={}
                for seq in (dense,sparse):
                    for rank,i in enumerate(seq,1):fused[i]=fused.get(i,0)+1/(60+rank)
                cand=sorted(fused,key=lambda i:-fused[i])[:15]
                scores=rr.predict([[g['patient_query'],chunks[i]['content']] for i in cand],batch_size=4)
                ranked=[i for _,i in sorted(zip(scores,cand),key=lambda x:-x[0])]
                ms=(time.perf_counter()-t)*1000+query_ms[qi]
                cover=[len(w&gold_grams[qi])/len(w) if w else 0 for w in cg]
                row={'case':g['test_case_id'],'dataset':name,'mode':mode,'store':store,'latency_ms':ms,
                     'top5':[chunks[i]['chunk_id'] for i in ranked[:5]],
                     'top5_cover':[cover[i] for i in ranked[:5]],'metrics':{}}
                for threshold in (0.3,0.5,0.7):
                    good={i for i,x in enumerate(cover) if x>=threshold}
                    row['metrics'][str(threshold)]={
                        **{f'hit@{k}':int(any(i in good for i in ranked[:k])) for k in (1,3,5)},
                        'mrr@5':next((1/r for r,i in enumerate(ranked[:5],1) if i in good),0),
                        'relevant_in_corpus':len(good),
                        'relevant_in_routed_pool':len(good.intersection(ids))}
                row['exact_old_id_hit@5']=int(any(chunks[i]['chunk_id'] in g['ground_truth_chunk_ids'] for i in ranked[:5])) if name=='old_192' else None
                detail.append(row)
        if (qi+1)%5==0:
            save('per_query.json',detail)
            print('Finished queries',qi+1,'/',len(gold),flush=True)
    for name,chunks in data.items():
        result={'chunks':len(chunks),'characters':stats([len(c['content']) for c in chunks]),
                'under_200_chars':sum(len(c['content'])<200 for c in chunks),'modes':{}}
        for mode in ('all','router'):
            rows=[r for r in detail if r['dataset']==name and r['mode']==mode]
            result['modes'][mode]={'latency_ms':stats([r['latency_ms'] for r in rows]),'cover':{}}
            for th in ('0.3','0.5','0.7'):
                result['modes'][mode]['cover'][th]={k:float(np.mean([r['metrics'][th][k] for r in rows]))
                                                     for k in rows[0]['metrics'][th]}
        report['results'][name]=result
    for mode in ('all','router'):
        base=[r for r in detail if r['dataset']=='old_192' and r['mode']==mode]
        for name in data:
            if name=='old_192':continue
            rows=[r for r in detail if r['dataset']==name and r['mode']==mode]
            delta=np.array([r['metrics']['0.5']['hit@5']-b['metrics']['0.5']['hit@5'] for r,b in zip(rows,base)])
            boot=np.mean(rng.choice(delta,size=(10000,len(delta)),replace=True),axis=1)
            report['paired_bootstrap'][f'{name}/{mode}']={'metric':'COVER 0.5 Hit@5 delta',
                    'delta':float(np.mean(delta)),'ci95':np.percentile(boot,[2.5,97.5]).tolist(),
                    'wins':int(sum(delta>0)),'losses':int(sum(delta<0))}
    report['input_hashes']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [OUT/'structure_400.json',OUT/'structure_512.json',ROOT/'Data/rag_chunks_with_page_index.json',
                      ROOT/'Data/chunking_eval/docling_chunks.json',ROOT/'Data/golden_dataset_v2.json']}
    save('per_query.json',detail)
    save('comparison.json',report)
    print('Saved comparison.json',flush=True)


if __name__=='__main__':main()
