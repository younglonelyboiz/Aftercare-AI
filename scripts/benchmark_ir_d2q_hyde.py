"""Offline D2Q + HyDE comparison on the frozen 50-query IR golden set."""
import json
import math
import os
import pathlib
import sys
import time
import types
import inspect
from statistics import median

import numpy as np
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / 'Data/ir_pipeline_eval/20261211_experiments/scripts/run_all_experiments.py'
source = SRC.read_text()
source = source.replace('ROOT = Path(r"d:\\Aftercare-AI")', f'ROOT = Path({str(ROOT)!r})')
source = source.replace('return cands, ranked[:5]', 'return cands, ranked[:10]')
source = source.replace('return cands, cands[:5]', 'return cands, cands[:10]')
source = source.replace('OUT_DIR = ROOT / "Data/ir_pipeline_eval/20261211_experiments"', 'OUT_DIR = Path("/tmp/aftercare_ir_benchmark_gpu")')
R = types.ModuleType('ir_harness_hyde')
R.__file__ = str(SRC)
sys.modules[R.__name__] = R
exec(compile(source, str(SRC), 'exec'), R.__dict__)
R.verify_sacred_files()
chunks, vecs = R.load_old192()
golden, dev_ids, _ = R.load_golden()
hype = json.loads((ROOT / 'Data/hype_questions.json').read_text())
hype_map = {x['chunk_id']: x['questions'] for x in hype['items'] if x.get('questions')}
ic = R.IndexedCorpus('old192', chunks, vecs, hype_map=hype_map)
vc = R.VectorDiskCache('old192_query')
rc = R.RerankDiskCache()

PROMPT = ('Viết một đoạn tài liệu hướng dẫn y khoa giả định dài 80–120 từ bằng tiếng Việt, '
          'có khả năng chứa thông tin liên quan đến câu hỏi bên dưới. Chỉ xuất đoạn văn, không mở đầu hay liệt kê. '
          'Tránh bịa số liệu, liều thuốc hoặc khẳng định chắc chắn khi thiếu ngữ cảnh. '
          'Văn bản này chỉ dùng để tìm tài liệu, không phải lời khuyên cho bệnh nhân.\n\nCâu hỏi: ')
MODEL = 'google/gemini-2.5-flash-lite'
DOC_FILE = ROOT / 'reports/IR_D2Q_HYDE_DOCS_20261214.json'
OUT_FILE = ROOT / 'reports/IR_D2Q_HYDE_THU_20261214.json'

def env_values():
    values = {}
    for line in (ROOT / '.env').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values

docs = json.loads(DOC_FILE.read_text()) if DOC_FILE.exists() else {}
if len(docs) < len(golden):
    env = env_values()
    endpoint = env.get('OPENROUTER_BASE_URL', 'https://openrouter.ai/api/v1').rstrip('/') + '/chat/completions'
    for i, q in enumerate(golden, 1):
        qid = q['test_case_id']
        if qid in docs:
            continue
        for attempt in range(4):
            try:
                t0 = time.perf_counter()
                response = requests.post(endpoint, headers={'Authorization': 'Bearer ' + env['OPENROUTER_API_KEY']},
                    json={'model': MODEL, 'messages': [{'role': 'user', 'content': PROMPT + q['patient_query']}],
                          'temperature': 0, 'max_tokens': 300}, timeout=60)
                response.raise_for_status()
                data = response.json()
                content = data['choices'][0]['message']['content'].strip()
                if not content:
                    raise ValueError('Empty HyDE document')
                docs[qid] = {'query': q['patient_query'], 'document': content,
                             'latency_s': round(time.perf_counter() - t0, 3), 'usage': data.get('usage', {})}
                DOC_FILE.write_text(json.dumps(docs, ensure_ascii=False, indent=2))
                print('generated', i, 'of', len(golden), qid, flush=True)
                break
            except Exception as exc:
                if attempt == 3:
                    raise
                print('retry', qid, type(exc).__name__, flush=True)
                time.sleep(2 ** attempt)

queries = [q['patient_query'] for q in golden]
hyde_docs = [docs[q['test_case_id']]['document'] for q in golden]
qvecs = vc.encode(queries, batch_size=8)
hvecs = vc.encode(hyde_docs, batch_size=8)

# Preserve the same candidate pool, routing and original-query reranker as the D2Q baseline.
fn_source = inspect.getsource(R.run_single_query)
# getsource đọc file gốc (chưa vá) nên phải mở rộng top 5 -> top 10 lần nữa.
fn_source = fn_source.replace('return cands, ranked[:5]', 'return cands, ranked[:10]').replace('return cands, cands[:5]', 'return cands, cands[:10]')
fn_source = fn_source.replace('ds_all = V[ids] @ qvec',
    'ds_all = V[ids] @ (hvec if variant == "replace" else (qvec + hvec) / np.linalg.norm(qvec + hvec) if variant == "expand" else qvec)')
fn_source = fn_source.replace('bm25_tokens(query)), dtype=np.float32)',
    'bm25_tokens(query + " " + hyde_doc if variant == "expand" else query)), dtype=np.float32)')
fn_source = fn_source.replace('        if spec.hype_dense and hype_ranked_parents:',
    '        if variant == "add":\n            hyde_scores = V[ids] @ hvec\n            for r, loc_j in enumerate(np.argsort(-hyde_scores, kind="stable")[:spec.candidate_k], 1):\n                gid = int(ids[loc_j])\n                stage1[gid] = stage1.get(gid, 0.0) + 1.0 / (spec.rrf_k + r)\n        if spec.hype_dense and hype_ranked_parents:')
fn_source = fn_source.replace('    rr_cache: RerankDiskCache | None,\n',
    '    rr_cache: RerankDiskCache | None,\n    hvec: np.ndarray, hyde_doc: str, variant: str,\n')
exec(compile(fn_source.replace('def run_single_query(', 'def run_hyde_query('), '<hyde_variant>', 'exec'), R.__dict__)

def metrics(rows):
    n = len(rows)
    result = {'n': n}
    for k in (1, 3, 5, 10):
        intersections = [len(set(r['top10_ids'][:k]) & set(r['gold'])) for r in rows]
        result[f'hit@{k}'] = sum(x > 0 for x in intersections) / n
        result[f'sufficiency_recall@{k}'] = result[f'hit@{k}']
        result[f'strict_recall@{k}'] = sum(x / len(r['gold']) for x, r in zip(intersections, rows)) / n
        result[f'precision@{k}'] = sum(x / k for x in intersections) / n
        result[f'mrr@{k}'] = sum(next((1 / i for i, cid in enumerate(r['top10_ids'][:k], 1)
                                      if cid in r['gold']), 0) for r in rows) / n
        def ndcg(row):
            dcg = sum(1 / math.log2(i + 1) for i, cid in enumerate(row['top10_ids'][:k], 1) if cid in row['gold'])
            ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(row['gold']), k) + 1))
            return dcg / ideal
        result[f'ndcg@{k}'] = sum(ndcg(row) for row in rows) / n
    result['candidate_hit'] = sum(bool(set(r['candidate_ids']) & set(r['gold'])) for r in rows) / n
    return result

results = {'model': MODEL, 'prompt': PROMPT, 'corpus': 'old192', 'golden_count': len(golden), 'variants': {}}
for variant in ('baseline', 'replace', 'add', 'expand'):
    for budget in (15, 10):
        name = f'd2q_{variant}_rerank{budget}'
        spec = R.ExpSpec(name, name, rerank_k=budget, doc2query_bm25=True)
        rows = []
        t0 = time.perf_counter()
        for q, qvec, hvec, doc in zip(golden, qvecs, hvecs, hyde_docs):
            routed = R.QueryRouter().route_query_store(q['patient_query'])
            if variant == 'baseline':
                cands, ranked = R.run_single_query(ic, q['patient_query'], qvec, routed, spec, rc)
            else:
                cands, ranked = R.run_hyde_query(ic, q['patient_query'], qvec, routed, spec, rc, hvec, doc, variant)
            rows.append({'id': q['test_case_id'], 'split': 'dev' if q['test_case_id'] in dev_ids else 'val',
                         'gold': sorted(set(q['ground_truth_chunk_ids'])),
                         'candidate_ids': [chunks[j]['chunk_id'] for j in cands],
                         'top10_ids': [chunks[j]['chunk_id'] for j in ranked]})
        results['variants'][name] = {'all': metrics(rows),
            'development': metrics([r for r in rows if r['split'] == 'dev']),
            'validation': metrics([r for r in rows if r['split'] == 'val']), 'per_query': rows}
        OUT_FILE.write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print(name, 'done', round(time.perf_counter() - t0, 1), 's', results['variants'][name]['all'], flush=True)
latencies = sorted(x['latency_s'] for x in docs.values())
results['generation'] = {'n': len(latencies), 'median_s': median(latencies),
    'p95_s': float(np.percentile(latencies, 95)),
    'total_prompt_tokens': sum(x['usage'].get('prompt_tokens', 0) for x in docs.values()),
    'total_completion_tokens': sum(x['usage'].get('completion_tokens', 0) for x in docs.values()),
    'reported_cost_usd': sum(float(x['usage'].get('cost', 0) or 0) for x in docs.values()),
    'documents_within_80_120_words': sum(80 <= len(x['document'].split()) <= 120 for x in docs.values())}
OUT_FILE.write_text(json.dumps(results, ensure_ascii=False, indent=2))
