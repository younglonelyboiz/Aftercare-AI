"""Build/search an offline IR index without touching application databases.

index --chunks chunks.json --output new-index-directory
search --index directory --query '...' --config child50 --store ALL
"""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from src.modules.knowledge.ir_index import HybridIndex,CONFIGS,make_children,rank_candidates


def models():
    import torch
    from huggingface_hub import snapshot_download
    device='cuda' if torch.cuda.is_available() else 'cpu'
    kw={'torch_dtype':torch.float16} if device=='cuda' else {}
    return torch,device,kw,{name:snapshot_download(name,local_files_only=True)
                            for name in ('BAAI/bge-m3','BAAI/bge-reranker-v2-m3')}


def build_index(chunks_path: Path, output: Path):
    if output.exists() and any(output.iterdir()):
        raise FileExistsError('Index output must be empty; existing indexes are not overwritten.')
    chunks=json.loads(chunks_path.read_text())
    if not chunks or len({c['chunk_id'] for c in chunks})!=len(chunks):
        raise ValueError('Empty corpus or duplicate chunk IDs')
    output.mkdir(parents=True,exist_ok=True)
    from sentence_transformers import SentenceTransformer
    torch,device,kw,paths=models()
    model=SentenceTransformer(paths['BAAI/bge-m3'],device=device,model_kwargs=kw,local_files_only=True)
    model.max_seq_length=1024
    texts,parents=make_children(chunks)
    E=model.encode([c['content'] for c in chunks],batch_size=4,normalize_embeddings=True)
    C=model.encode(texts,batch_size=4,normalize_embeddings=True)
    np.savez_compressed(output/'vectors.npz',parents=E,children=C,child_parents=parents)
    (output/'chunks.json').write_text(json.dumps(chunks,ensure_ascii=False,indent=2))
    manifest={'embedding_revision':Path(paths['BAAI/bge-m3']).name,
              'reranker_revision':Path(paths['BAAI/bge-reranker-v2-m3']).name,
              'embedding_max_tokens':1024,'reranker_max_tokens':1024,'parent_count':len(chunks),
              'child_count':len(texts),'source_chunks_sha256':hashlib.sha256(chunks_path.read_bytes()).hexdigest(),
              'files':{name:hashlib.sha256((output/name).read_bytes()).hexdigest() for name in ['chunks.json','vectors.npz']}}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest


def search(index_path: Path, query: str, *, config='child50',store='ALL',top_k=5):
    if not query.strip():raise ValueError('Query must not be empty')
    if top_k<1:raise ValueError('top_k must be positive')
    manifest=json.loads((index_path/'manifest.json').read_text())
    for name,digest in manifest['files'].items():
        if hashlib.sha256((index_path/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Index artifact changed: '+name)
    chunks=json.loads((index_path/'chunks.json').read_text())
    with np.load(index_path/'vectors.npz',allow_pickle=False) as data:
        idx=HybridIndex(chunks,data['parents'],data['children'],data['child_parents'])
    from sentence_transformers import SentenceTransformer,CrossEncoder
    from huggingface_hub import snapshot_download
    torch,device,kw,_=models()
    embed_path=snapshot_download('BAAI/bge-m3',revision=manifest['embedding_revision'],local_files_only=True)
    model=SentenceTransformer(embed_path,device=device,model_kwargs=kw,local_files_only=True)
    model.max_seq_length=manifest['embedding_max_tokens']
    q=model.encode(query,normalize_embeddings=True)
    del model;gc.collect()
    if device=='cuda':torch.cuda.empty_cache()
    cfg=CONFIGS[config]
    ids,_=idx.candidates(query,q,cfg,store)
    if not ids:return []
    scores={}
    if cfg.blend!=1:
        rerank_path=snapshot_download('BAAI/bge-reranker-v2-m3',revision=manifest['reranker_revision'],local_files_only=True)
        rr=CrossEncoder(rerank_path,device=device,model_kwargs=kw,local_files_only=True,
                        max_length=manifest['reranker_max_tokens'])
        scores=dict(zip(ids,map(float,rr.predict([[query,chunks[i]['content']] for i in ids],batch_size=4))))
    ranked=rank_candidates(ids,scores,cfg)[:top_k]
    return [{**chunks[i],'rank':r,'rerank_score':scores.get(i)} for r,i in enumerate(ranked,1)]


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest='command',required=True)
    build=sub.add_parser('index');build.add_argument('--chunks',type=Path,required=True);build.add_argument('--output',type=Path,required=True)
    query=sub.add_parser('search');query.add_argument('--index',type=Path,required=True);query.add_argument('--query',required=True)
    query.add_argument('--config',choices=list(CONFIGS),default='child50');query.add_argument('--store',default='ALL');query.add_argument('--top-k',type=int,default=5)
    args=ap.parse_args()
    result=build_index(args.chunks,args.output) if args.command=='index' else search(args.index,args.query,config=args.config,store=args.store,top_k=args.top_k)
    print(json.dumps(result,ensure_ascii=False,indent=2))
