# Cache benchmark

Pool cố định; L2 cosine trong RAM và model PyTorch. Số đo không bao gồm Redis, PostgreSQL, ONNX, RAG hoặc đầu-cuối.

| Mode | Variant | Hit đúng | Hit sai | Seed sai | NLI cặp/query | p50/p95 cache (ms) |
|---|---|---:|---:|---:|---:|---:|
| common | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.00/0.00 |
| common | B0 | 20/25 | 0/50 | 0/25 | 0.00 | 118.66/143.82 |
| common | B1 | 20/25 | 0/50 | 0/25 | 0.00 | 119.27/133.11 |
| tuned | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.00/0.00 |
| tuned | B0 | 12/25 | 0/50 | 0/25 | 0.00 | 118.57/135.75 |
| tuned | B1 | 24/25 | 0/50 | 0/25 | 0.00 | 119.59/136.47 |

Chi tiết Wilson 95%, loại đối kháng, HIT/MISS/BYPASS và trace: `report.json`, `traces.jsonl`.
End-to-end: N/A. B-1 luôn chuyển tiếp; latency này không phải latency RAG.
