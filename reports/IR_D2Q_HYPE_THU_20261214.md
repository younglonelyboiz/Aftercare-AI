# Thử HyPE trên nền D2Q — 14/12/2026

## Thiết lập

Thử offline trên commit `a45ece0`, corpus cũ 192 chunk, 50 câu `Data/golden_dataset_v2.json` (30 development, 20 validation), cùng nhãn exact-ID và cùng harness với [lần đo D2Q](IR_D2Q_DO_LAI_20261214.md). Cả hai cấu hình đều có BM25 + D2Q, dense BGE-M3, RRF(k=60), reranker `bge-reranker-v2-m3` trên RTX 3050 Ti. Cấu hình thử thêm **HyPE dense**: encode 794 câu hỏi giả định có sẵn; giữ 588 vector có cosine với chunk cha ≥ 0,60; lấy tối đa 15 câu hỏi gần query để đưa chunk cha thành danh sách thứ ba trong RRF với trọng số 0,5. Không gọi LLM. Đây là một cấu hình HyPE đã có trong harness, không phải quét tham số mới.

Các chỉ số dùng exact ID của 1–2 chunk đúng đã gán cho mỗi câu. Hit@k = Sufficiency Recall@k vì mọi câu là EQUIVALENT. Strict Recall@k là tỷ lệ chunk đúng trung bình; Precision và nDCG bị giới hạn bởi bộ nhãn chưa đầy đủ. Candidate hit là tỷ lệ câu có ít nhất một chunk đúng trước rerank. Top 10 chỉ để đánh giá; chatbot trả tối đa 5 đoạn.

## Kết quả 50 câu

| Chỉ số | D2Q, rerank 15 | D2Q + HyPE, rerank 15 | D2Q, rerank 10 | D2Q + HyPE, rerank 10 |
|---|---:|---:|---:|---:|
| Hit@1 | 64% | 64% | 64% | **68%** |
| Hit@3 | 80% | 78% | 82% | 82% |
| Hit@5 | 88% | 88% | 90% | 90% |
| Strict Recall@3 | 58% | 57% | 60% | 60% |
| Strict Recall@5 | 72% | 71% | 75% | 74% |
| Strict Recall@10 | 79% | 79% | 78% | 79% |
| Precision@5 | 25,2% | 24,8% | 26,0% | 25,6% |
| MRR@5 | 0,728 | 0,722 | 0,737 | **0,750** |
| nDCG@5 | 0,651 | 0,641 | 0,666 | 0,666 |
| Candidate hit | 92% | 94% | 92% | 94% |

Ở rerank 15, HyPE đưa thêm TC34 và TC45 vào top 10, nhưng **không thêm câu đúng trong top 5**; TC35 rớt khỏi top 3. Ở rerank 10, TC10 và TC39 lên top 1, TC31 vào top 3, TC35 rớt khỏi top 3, TC45 vào top 10; Hit@5 không đổi. Tất cả chênh lệch chỉ tương ứng 1–2 câu trên 50, chưa đủ để kết luận chất lượng tăng ổn định.

## Development / validation

| Cấu hình | Dev H@5 (30) | Dev MRR@5 | Val H@5 (20) | Val MRR@5 |
|---|---:|---:|---:|---:|
| D2Q, k15 | 80,0% | 0,644 | 100% | 0,854 |
| D2Q + HyPE, k15 | 80,0% | 0,644 | 100% | 0,839 |
| D2Q, k10 | 83,3% | 0,651 | 100% | 0,867 |
| D2Q + HyPE, k10 | 83,3% | 0,670 | 100% | 0,871 |

## Kết luận và giới hạn

**Chưa bật HyPE trong pipeline mặc định.** Ở ngân sách 15 hiện hành, nó không cải thiện Hit@5 và giảm MRR/nDCG. Ở ngân sách 10, tăng Hit@1 thêm hai câu và MRR@5 thêm 0,013, nhưng Hit@5 không đổi và Strict Recall@5 giảm một điểm. Việc thêm 794 embedding và một nhánh truy hồi chưa có lợi ích rõ ràng. Nên kiểm tra trên bộ câu hỏi mới, gán nhãn độc lập trước khi quyết định.

Đây là phép đo offline trên file corpus cũ, không chạy qua PostgreSQL, cổng duyệt hoặc chatbot. Rerank logits được cache giữa các cấu hình trên cùng GPU; thời gian thực thi benchmark không phải latency production. Validation đã được xem ở những phép thử trước. [Kết quả từng câu](IR_D2Q_HYPE_THU_20261214.json) và [script chạy lại](../scripts/benchmark_ir_d2q_hype.py) đi kèm. Chạy: `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 IR_RERANK_DEVICE=cuda IR_THREADS=4 python scripts/benchmark_ir_d2q_hype.py`.
