# Thử HyDE trên nền D2Q — 14/12/2026

## Thiết lập

Đo offline trên corpus cũ 192 chunk và 50 câu trong `Data/golden_dataset_v2.json` (30 development, 20 validation), cùng nhãn exact-ID và cùng pipeline với [lần đo D2Q](IR_D2Q_DO_LAI_20261214.md): BM25 ghép câu hỏi D2Q, dense BGE-M3, RRF(k=60), reranker `bge-reranker-v2-m3`. Mỗi nhánh lấy tối đa 15 ứng viên; rerank 15 (cấu hình đang dùng) và 10. Reranker luôn chấm bằng câu hỏi gốc. Hai cấu hình nền trong lần chạy này khớp số liệu D2Q đã báo cáo.

Sinh một đoạn tài liệu giả định cho mỗi câu bằng `google/gemini-2.5-flash-lite` qua OpenRouter (`temperature=0`, tối đa 300 token), rồi thử ba cách dùng:

- **Thay:** vector HyDE thay vector câu hỏi trong dense; BM25 vẫn dùng câu hỏi gốc.
- **Thêm:** vector HyDE tạo danh sách thứ ba trong RRF, trọng số 1; dense và BM25 gốc giữ nguyên.
- **Mở rộng:** dense dùng vector chuẩn hóa của tổng vector câu hỏi và HyDE; BM25 dùng câu hỏi nối với HyDE.

Mọi biến thể đều giữ router, corpus, D2Q và reranker như nền. Hit@k = Sufficiency Recall@k vì nhãn của tất cả câu là EQUIVALENT. Strict Recall@k là trung bình tỷ lệ chunk đúng lấy được trên mỗi câu. Top 10 chỉ để đánh giá; chatbot thực tế trả tối đa 5 đoạn.

## Kết quả 50 câu

| Chỉ số | D2Q nền | HyDE thay | HyDE thêm | HyDE mở rộng |
|---|---:|---:|---:|---:|
| **Rerank 15** |||||
| Hit@1 | 64% | 64% | 64% | 60% |
| Hit@3 | 80% | 78% | 76% | 74% |
| Hit@5 | 88% | **92%** | 90% | 88% |
| Strict Recall@5 | 72% | 74% | 71% | 74% |
| Strict Recall@10 | 79% | 80% | 77% | 80% |
| Precision@5 | 25,2% | 25,6% | 24,8% | 25,6% |
| MRR@5 | 0,728 | 0,733 | 0,721 | 0,694 |
| nDCG@5 | 0,651 | 0,657 | 0,638 | 0,645 |
| Candidate hit | 92% | 94% | 90% | 92% |
| **Rerank 10** |||||
| Hit@1 | 64% | 64% | 64% | 64% |
| Hit@3 | 82% | 78% | 76% | 82% |
| Hit@5 | 90% | 86% | 88% | 88% |
| Strict Recall@5 | 75% | 69% | 73% | 77% |
| Strict Recall@10 | 78% | 75% | 76% | 81% |
| MRR@5 | 0,737 | 0,717 | 0,717 | 0,732 |
| nDCG@5 | 0,666 | 0,635 | 0,646 | 0,683 |
| Candidate hit | 92% | 88% | 88% | 90% |

Ở rerank 15, **HyDE thay** đưa TC25 và TC34 vào top 5, không làm rớt câu nào khỏi top 5; Hit@5 tăng 2/50 câu, Strict Recall@10 gần như không đổi (79% → 80%). Tuy nhiên ở rerank 10 thì TC11, TC25 rớt khỏi top 5. **HyDE thêm** tăng TC25, TC34 nhưng làm rớt TC23 ở rerank 15. **HyDE mở rộng** tăng TC25, TC34 nhưng làm rớt TC09 và TC46, nên Hit@5 không đổi.

## Development và validation

| Cấu hình | Dev Hit@5 (30) | Dev MRR@5 | Val Hit@5 (20) | Val MRR@5 |
|---|---:|---:|---:|---:|
| D2Q, rerank 15 | 80,0% | 0,644 | 100% | 0,854 |
| HyDE thay, rerank 15 | 86,7% | 0,656 | 100% | 0,850 |
| HyDE thêm, rerank 15 | 83,3% | 0,639 | 100% | 0,845 |
| HyDE mở rộng, rerank 15 | 86,7% | 0,642 | 90% | 0,773 |
| D2Q, rerank 10 | 83,3% | 0,651 | 100% | 0,867 |
| HyDE thay, rerank 10 | 76,7% | 0,626 | 100% | 0,854 |
| HyDE thêm, rerank 10 | 80,0% | 0,609 | 100% | 0,879 |
| HyDE mở rộng, rerank 10 | 86,7% | 0,675 | 90% | 0,817 |

## Tài nguyên và kết luận

50 lượt sinh mất median **1,919 giây/câu**, p95 **2,701 giây/câu**. OpenRouter báo tổng 5.971 prompt token, 7.541 completion token và **0,003614 USD** cho 50 câu. Đây là chi phí sinh đoạn giả định, chưa tính embedding HyDE và truy hồi. Prompt yêu cầu 80–120 từ nhưng model chỉ tuân thủ ở 24/50 đoạn; độ dài thực tế 68–228 từ. Các đoạn giả định chỉ dùng làm tín hiệu tìm kiếm, không được xem là nguồn chứng cứ y khoa.

**Chưa bật HyDE mặc định.** Biến thể “thay” cải thiện Hit@5 ở ngân sách 15 thêm hai câu nhưng không ổn định khi rerank 10 (Hit@5 giảm 90% → 86%) và phải thêm một lượt LLM mỗi truy vấn. Hai biến thể kia không cải thiện đồng đều. Cần một bộ câu hỏi độc lập mới trước khi kết luận lợi ích tổng quát; validation hiện tại đã được xem trong các phép thử trước.

Phép đo chạy trên file corpus cũ, không qua PostgreSQL, cổng duyệt hay chatbot. CUDA không khởi tạo được trong phiên này dù `nvidia-smi` thấy GPU; reranker chạy CPU, dùng cùng checkpoint và cache logits, nên số chất lượng có thể so sánh với nền nhưng thời gian chạy benchmark không phải latency production. [Kết quả từng câu](IR_D2Q_HYDE_THU_20261214.json), [đoạn HyDE đã sinh](IR_D2Q_HYDE_DOCS_20261214.json) và [script chạy lại](../scripts/benchmark_ir_d2q_hyde.py) đi kèm. Script dùng lại đoạn đã lưu và không gọi API lần nữa nếu đủ 50 câu.

**Đính chính (14/12/2026):** bản đầu của báo cáo này ghi Strict Recall@10 của ba biến thể HyDE là 74% / 71% / 74%. Số đó sai: hàm truy hồi HyDE được dựng lại từ mã nguồn gốc của harness (chưa mở rộng top 5 lên top 10), nên các biến thể HyDE chỉ lưu 5 kết quả và Strict Recall@10 thực chất là Strict Recall@5. Script đã sửa và chạy lại từ đoạn HyDE đã lưu (không gọi API lại); mọi chỉ số top 1–5 giữ nguyên, chỉ Strict Recall@10 thay đổi.
