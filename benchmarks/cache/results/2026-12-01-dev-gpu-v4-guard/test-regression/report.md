# Cache benchmark

Pool cố định; L2 cosine trong RAM và model PyTorch. Số đo không bao gồm Redis, PostgreSQL, ONNX, RAG hoặc đầu-cuối.

| Mode | Variant | Hit đúng | Hit sai | Seed sai | NLI cặp/query | p50/p95 cache (ms) |
|---|---|---:|---:|---:|---:|---:|
| common | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.01/0.01 |
| common | B0 | 17/25 | 0/50 | 0/25 | 0.00 | 18.78/20.12 |
| common | B1 | 17/25 | 0/50 | 0/25 | 0.00 | 18.87/20.81 |
| common | B2 | 13/25 | 0/50 | 0/25 | 0.31 | 18.89/36.46 |
| common | B3 | 13/25 | 0/50 | 0/25 | 0.31 | 18.88/37.89 |
| common | B4a | 16/25 | 0/50 | 0/25 | 0.16 | 18.92/37.92 |
| common | B4b | 14/25 | 0/50 | 0/25 | 0.16 | 18.99/38.01 |
| common | B5 | 16/25 | 0/50 | 0/25 | 0.13 | 19.02/37.43 |
| tuned | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.01/0.01 |
| tuned | B0 | 10/25 | 0/50 | 0/25 | 0.00 | 18.80/19.94 |
| tuned | B1 | 21/25 | 0/50 | 0/25 | 0.00 | 19.02/21.07 |
| tuned | B2 | 12/25 | 0/50 | 0/25 | 0.28 | 19.04/36.27 |
| tuned | B3 | 16/25 | 0/50 | 0/25 | 0.46 | 19.16/38.09 |
| tuned | B4a | 22/25 | 1/50 | 0/25 | 0.23 | 19.39/38.37 |
| tuned | B4b | 16/25 | 0/50 | 0/25 | 0.19 | 19.12/38.33 |
| tuned | B5 | 19/25 | 0/50 | 0/25 | 0.13 | 19.22/37.25 |

Chi tiết Wilson 95%, loại đối kháng, HIT/MISS/BYPASS và trace: `report.json`, `traces.jsonl`.
End-to-end: N/A. B-1 luôn chuyển tiếp; latency này không phải latency RAG.
