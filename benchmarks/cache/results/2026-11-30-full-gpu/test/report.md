# Cache benchmark

Pool cố định; L2 cosine trong RAM và model PyTorch. Số đo không bao gồm Redis, PostgreSQL, ONNX, RAG hoặc đầu-cuối.

| Mode | Variant | Hit đúng | Hit sai | Seed sai | NLI cặp/query | p50/p95 cache (ms) |
|---|---|---:|---:|---:|---:|---:|
| common | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.01/0.01 |
| common | B0 | 17/25 | 0/50 | 0/25 | 0.00 | 19.02/20.30 |
| common | B1 | 9/25 | 0/50 | 0/25 | 0.00 | 19.15/20.72 |
| common | B2 | 13/25 | 0/50 | 0/25 | 0.31 | 18.94/35.94 |
| common | B3 | 7/25 | 0/50 | 0/25 | 0.17 | 19.07/36.60 |
| common | B4a | 9/25 | 0/50 | 0/25 | 0.08 | 19.07/36.52 |
| common | B4b | 7/25 | 0/50 | 0/25 | 0.08 | 19.14/36.71 |
| common | B5 | 8/25 | 0/50 | 0/25 | 0.04 | 19.10/21.03 |
| tuned | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.01/0.01 |
| tuned | B0 | 10/25 | 0/50 | 0/25 | 0.00 | 18.98/19.81 |
| tuned | B1 | 10/25 | 2/50 | 0/25 | 0.00 | 19.07/20.49 |
| tuned | B2 | 11/25 | 0/50 | 0/25 | 0.28 | 19.21/36.05 |
| tuned | B3 | 8/25 | 0/50 | 0/25 | 0.22 | 19.17/37.00 |
| tuned | B4a | 10/25 | 1/50 | 0/25 | 0.11 | 19.01/36.76 |
| tuned | B4b | 8/25 | 0/50 | 0/25 | 0.11 | 19.20/36.78 |
| tuned | B5 | 9/25 | 0/50 | 0/25 | 0.09 | 19.27/29.69 |

Chi tiết Wilson 95%, loại đối kháng, HIT/MISS/BYPASS và trace: `report.json`, `traces.jsonl`.
End-to-end: N/A. B-1 luôn chuyển tiếp; latency này không phải latency RAG.
