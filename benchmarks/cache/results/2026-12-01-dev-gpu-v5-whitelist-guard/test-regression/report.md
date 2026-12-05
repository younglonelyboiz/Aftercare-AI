# Cache benchmark

Pool cố định; L2 cosine trong RAM và model PyTorch. Số đo không bao gồm Redis, PostgreSQL, ONNX, RAG hoặc đầu-cuối.

| Mode | Variant | Hit đúng | Hit sai | Seed sai | NLI cặp/query | p50/p95 cache (ms) |
|---|---|---:|---:|---:|---:|---:|
| common | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.01/0.01 |
| common | B0 | 20/25 | 0/50 | 0/25 | 0.00 | 20.31/22.30 |
| common | B1 | 20/25 | 0/50 | 0/25 | 0.00 | 20.56/22.93 |
| common | B2 | 15/25 | 0/50 | 0/25 | 0.37 | 20.51/38.18 |
| common | B3 | 15/25 | 0/50 | 0/25 | 0.37 | 20.64/40.78 |
| common | B4a | 19/25 | 0/50 | 0/25 | 0.18 | 20.42/39.84 |
| common | B4b | 16/25 | 0/50 | 0/25 | 0.18 | 20.76/40.43 |
| common | B5 | 18/25 | 0/50 | 0/25 | 0.15 | 20.68/39.88 |
| tuned | B-1 | 0/25 | 0/50 | 0/25 | 0.00 | 0.01/0.01 |
| tuned | B0 | 12/25 | 0/50 | 0/25 | 0.00 | 20.38/22.08 |
| tuned | B1 | 24/25 | 0/50 | 0/25 | 0.00 | 20.76/23.24 |
| tuned | B2 | 14/25 | 0/50 | 0/25 | 0.31 | 20.69/38.56 |
| tuned | B3 | 18/25 | 0/50 | 0/25 | 0.51 | 21.45/44.21 |
| tuned | B4a | 25/25 | 1/50 | 0/25 | 0.26 | 21.26/41.69 |
| tuned | B4b | 18/25 | 0/50 | 0/25 | 0.22 | 20.74/41.55 |
| tuned | B5 | 22/25 | 0/50 | 0/25 | 0.13 | 21.12/39.28 |

Chi tiết Wilson 95%, loại đối kháng, HIT/MISS/BYPASS và trace: `report.json`, `traces.jsonl`.
End-to-end: N/A. B-1 luôn chuyển tiếp; latency này không phải latency RAG.
