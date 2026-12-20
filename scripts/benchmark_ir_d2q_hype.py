import importlib.util, json, os, pathlib, sys, time, hashlib, math, types
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parents[1]
SRC=ROOT/'Data/ir_pipeline_eval/20261211_experiments/scripts/run_all_experiments.py'
s=SRC.read_text()
s=s.replace('ROOT = Path(r"d:\\Aftercare-AI")', f'ROOT = Path({str(ROOT)!r})')
s=s.replace('return cands, ranked[:5]', 'return cands, ranked[:10]')
s=s.replace('return cands, cands[:5]', 'return cands, cands[:10]')
s=s.replace('OUT_DIR = ROOT / "Data/ir_pipeline_eval/20261211_experiments"', 'OUT_DIR = Path("/tmp/aftercare_ir_benchmark_gpu")')
R=types.ModuleType('ir_harness'); R.__file__=str(SRC); sys.modules[R.__name__]=R
exec(compile(s,str(SRC),'exec'),R.__dict__)
R.verify_sacred_files()
chunks,vecs=R.load_old192(); golden,dev_ids,val_ids=R.load_golden()
hype=json.loads((ROOT/'Data/hype_questions.json').read_text())
hype_map={i['chunk_id']:i['questions'] for i in hype['items'] if i.get('questions')}
texts=[]; parents=[]
idx={c['chunk_id']:i for i,c in enumerate(chunks)}
for cid,questions in hype_map.items():
 if cid in idx:
  for q in questions: texts.append(q); parents.append(idx[cid])
vc=R.VectorDiskCache('old192_query')
hq_vecs=vc.encode(texts,batch_size=16)
hq_parents=np.asarray(parents,dtype=np.int32)
hq_selfcos=np.sum(hq_vecs*vecs[hq_parents],axis=1)
print('HyPE questions',len(texts),'retained at 0.60',int((hq_selfcos>=0.60).sum()),flush=True)
ic=R.IndexedCorpus('old192',chunks,vecs,hype_map=hype_map,hype_vecs_info=(hq_vecs,hq_parents,hq_selfcos))
vc=R.VectorDiskCache('old192_query'); rc=R.RerankDiskCache()
t0=time.perf_counter(); qvecs=vc.encode([q['patient_query'] for q in golden],batch_size=8)
print('Query vectors ready',round(time.perf_counter()-t0,1),'s',flush=True)
results={}; by_id={c['chunk_id']:c for c in chunks}
for hype in (False,True):
 for budget in (15,10):
  name=f"d2q_{'hype_' if hype else ''}rerank{budget}"
  spec=R.ExpSpec(name,name,rerank_k=budget,doc2query_bm25=True,hype_dense=hype,hype_min_cos=0.60,hype_weight=0.5)
  rows=[]; t=time.perf_counter()
  for idx,(q,v) in enumerate(zip(golden,qvecs),1):
   routed=R.QueryRouter().route_query_store(q['patient_query'])
   cand,ranked=R.run_single_query(ic,q['patient_query'],v,routed,spec,rc)
   gold=set(q['ground_truth_chunk_ids']); cids=[chunks[i]['chunk_id'] for i in cand]; ids=[chunks[i]['chunk_id'] for i in ranked]
   rows.append({'id':q['test_case_id'],'split':'dev' if q['test_case_id'] in dev_ids else 'val','gold':sorted(gold),'candidate_ids':cids,'top10_ids':ids})
   if idx%10==0:print(name,idx,'of 50',round(time.perf_counter()-t,1),'s',flush=True)
  def calc(sub):
   n=len(sub); out={'n':n}
   for k in (1,3,5,10):
    out[f'hit@{k}']=sum(bool(set(r['top10_ids'][:k])&set(r['gold'])) for r in sub)/n
    out[f'sufficiency_recall@{k}']=out[f'hit@{k}']
    out[f'strict_recall@{k}']=sum(len(set(r['top10_ids'][:k])&set(r['gold']))/len(r['gold']) for r in sub)/n
    out[f'precision@{k}']=sum(len(set(r['top10_ids'][:k])&set(r['gold']))/k for r in sub)/n
    out[f'mrr@{k}']=sum(next((1/i for i,cid in enumerate(r['top10_ids'][:k],1) if cid in r['gold']),0) for r in sub)/n
    def ndcg(r):
     dcg=sum((1/math.log2(i+1)) for i,cid in enumerate(r['top10_ids'][:k],1) if cid in r['gold'])
     ideal=sum(1/math.log2(i+1) for i in range(1,min(len(r['gold']),k)+1))
     return dcg/ideal
    out[f'ndcg@{k}']=sum(ndcg(r) for r in sub)/n
   out['candidate_hit']=sum(bool(set(r['candidate_ids'])&set(r['gold'])) for r in sub)/n
   return out
  results[name]={'all':calc(rows),'development':calc([r for r in rows if r['split']=='dev']),'validation':calc([r for r in rows if r['split']=='val']),'per_query':rows}
  print(name,'metrics',results[name]['all'],flush=True)
  (ROOT/'reports/IR_D2Q_HYPE_THU_20261214.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
print('done',flush=True)
