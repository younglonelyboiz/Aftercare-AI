import importlib.util, json, os, pathlib, sys, time, hashlib, math, types
import numpy as np
ROOT=pathlib.Path('/home/hoangduc/Documents/Aftercare-AI')
SRC=ROOT/'Data/ir_pipeline_eval/20261211_experiments/scripts/run_all_experiments.py'
s=SRC.read_text()
s=s.replace('ROOT = Path(r"d:\\Aftercare-AI")', f'ROOT = Path({str(ROOT)!r})')
s=s.replace('return cands, ranked[:5]', 'return cands, ranked[:10]')
s=s.replace('return cands, cands[:5]', 'return cands, cands[:10]')
s=s.replace('OUT_DIR = ROOT / "Data/ir_pipeline_eval/20261211_experiments"', 'OUT_DIR = Path("/tmp/aftercare_ir_benchmark_gpu")')
s=s.replace('RR_MODEL = "BAAI/bge-reranker-v2-m3"','RR_MODEL = "BAAI/bge-reranker-base"').replace('RR_REV = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"','RR_REV = "2cfc18c9415c912f9d8155881c133215df768a70"').replace('max_length=MAX_SEQ_LEN, local_files_only=True)','max_length=512, local_files_only=True)').replace('"rerank_logits.json"','"rerank_logits_base.json"')
R=types.ModuleType('ir_harness'); R.__file__=str(SRC); sys.modules[R.__name__]=R
exec(compile(s,str(SRC),'exec'),R.__dict__)
R.verify_sacred_files()
chunks,vecs=R.load_old192(); golden,dev_ids,val_ids=R.load_golden()
hype=json.loads((ROOT/'Data/hype_questions.json').read_text())
hype_map={i['chunk_id']:i['questions'] for i in hype['items'] if i.get('questions')}
ic=R.IndexedCorpus('old192',chunks,vecs,hype_map=hype_map)
vc=R.VectorDiskCache('old192_query'); rc=R.RerankDiskCache()
t0=time.perf_counter(); qvecs=vc.encode([q['patient_query'] for q in golden],batch_size=8)
print('Query vectors ready',round(time.perf_counter()-t0,1),'s',flush=True)
import math
def metr(rows):
  n=len(rows); o={}
  for k in (1,3,5,10):
    o[f'hit@{k}']=sum(bool(set(r['t'][:k])&r['g']) for r in rows)/n
    o[f'strict@{k}']=sum(len(set(r['t'][:k])&r['g'])/len(r['g']) for r in rows)/n
  o['mrr@5']=sum(next((1/i for i,c in enumerate(r['t'][:5],1) if c in r['g']),0) for r in rows)/n
  def nd(r):
    d=sum(1/math.log2(i+1) for i,c in enumerate(r['t'][:5],1) if c in r['g']); return d/sum(1/math.log2(i+1) for i in range(1,min(len(r['g']),5)+1))
  o['ndcg@5']=sum(nd(r) for r in rows)/n
  return o
out={}
def dense(routing):
  rows=[]
  for q,v in zip(golden,qvecs):
    rs=R.QueryRouter().route_query_store(q['patient_query'])
    st=rs if (routing and rs in (R.KHO_1,R.KHO_2)) else 'ALL'
    ids,_=ic.get_store_pool(st,False,False)
    sc=ic.base_vecs[ids]@v; top=[chunks[int(ids[j])]['chunk_id'] for j in np.argsort(-sc,kind='stable')[:10]]
    rows.append({'t':top,'g':set(q['ground_truth_chunk_ids'])})
  return rows
for name,kw in [('rerank_base',{})]:
  spec=R.ExpSpec(name,name,rerank_k=15,**kw); rows=[]
  for q,v in zip(golden,qvecs):
    c,rk=R.run_single_query(ic,q['patient_query'],v,R.QueryRouter().route_query_store(q['patient_query']),spec,rc)
    rows.append({'t':[chunks[i]['chunk_id'] for i in rk],'g':set(q['ground_truth_chunk_ids'])})
  out[name]=metr(rows)
for k,v in out.items(): print(f"{k:14s}",{m:round(x,3) for m,x in v.items()})
json.dump(out,open(str(ROOT/'reports/IR_CHUOI_CUNG_HE_20261217.json')+'.base','w'),indent=1)
