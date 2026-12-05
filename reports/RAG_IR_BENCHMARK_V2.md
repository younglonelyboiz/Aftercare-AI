# Đánh giá truy hồi (IR) của RAG: đổi reranker sang bge-reranker-v2-m3

## 1. Kết luận

Bộ đánh giá mới có 50 câu hỏi, khó hơn và rộng hơn bộ 20 câu cũ. Trên bộ này, đổi Cross-Encoder từ `BAAI/bge-reranker-base` sang `BAAI/bge-reranker-v2-m3` cho kết quả tốt hơn ở **mọi chỉ số**:

- **Hit@1:** 50,0% → **62,0%** (+12 điểm).
- **MRR@5:** 0,590 → **0,708**.
- **Strict Recall@10:** 77,0% → **82,0%**.

Với reranker cũ, bước rerank còn làm kết quả **kém hơn** so với không rerank (Hit@5 84% → 74%). Với reranker mới, rerank là cấu hình tốt nhất trong 4 cấu hình.

## 2. Thiết lập thực nghiệm

| Thành phần | Giá trị |
|---|---|
| Kho tri thức | 192 chunk trong `medical_knowledge_chunks` (BYT 1851 + GINA 2023), Kho 1 cấp cứu: 28 chunk, Kho 2 chăm sóc: 164 chunk |
| Embedding | `BAAI/bge-m3` (1024 chiều) |
| Router | Định tuyến 2 kho bằng từ khoá, câu không rõ kho thì tìm trên toàn kho |
| Hybrid | Dense + BM25, gộp bằng RRF (k = 60) |
| Rerank | Cross-Encoder chấm lại 15 ứng viên đầu sau RRF |
| Reranker cũ | `BAAI/bge-reranker-base` |
| Reranker mới | `BAAI/bge-reranker-v2-m3`, chạy fp16 trên GPU |
| Script | `scripts/benchmark_2_stores_configurations.py` (giữ nguyên cách tính, chỉ đổi file golden và model rerank) |

4 cấu hình được so sánh:

1. Dense trên toàn bộ kho (baseline).
2. Router 2 kho + Dense.
3. Router 2 kho + Hybrid RRF.
4. Router 2 kho + Hybrid RRF + Rerank.

## 3. Bộ câu hỏi đánh giá: `Data/golden_dataset_v2.json`

- **Quy mô:** 50 câu, gồm 20 câu của bộ cũ `Data/golden_dataset.json` và 30 câu mới (TC21–TC50).
- **Cách viết:** câu hỏi theo giọng người bệnh. Các chủ đề mới gồm: chỉ dùng SABA, nguy cơ tử vong, hen nghề nghiệp, tuân thủ thuốc, liều tối đa ICS-formoterol, COVID-19, béo phì, kinh nguyệt, phẫu thuật, lo âu/trầm cảm, dị ứng thức ăn, kế hoạch hành động, đo hô hấp ký, tăng bậc, chuyển tuyến, SLIT, hen nặng, montelukast, tiotropium, tác dụng phụ OCS, lưu lượng đỉnh, dị nguyên, người cao tuổi, chẹn beta, mức liều ICS, tái khám, kháng sinh.
- **Nhãn:** mỗi câu có **1–2 chunk đúng** (40 câu có 2 chunk, 10 câu có 1 chunk), được chọn bằng cách quét từ khoá trên toàn bộ 192 chunk rồi đọc lại nội dung. 20 câu cũ giữ nhãn gốc, trừ hai câu:
  - TC16: dùng `BYT-P44-02` + `GINA-P44-02`. Đoạn BYT-P44-02 trả lời trực tiếp câu hỏi nhưng trước đây bị thiếu.
  - TC20: thêm `GINA-P36-01` vì nhãn gốc chỉ có 1 chunk.
- **Loại câu:** mọi câu đều là `EQUIVALENT`, tức chỉ cần lấy được một chunk đúng là đủ bằng chứng.

## 4. Kết quả chính

Bảng dưới là kết quả trên golden v2 với 50 câu.

| Chỉ số | Ý nghĩa | 3. Hybrid (không rerank) | 4. + Rerank cũ (base) | 4. + Rerank mới (v2-m3) |
|---|---|---|---|---|
| Hit@1 | Kết quả đầu tiên có đúng không | 50,0% | 50,0% | **62,0%** |
| Hit@3 | Top 3 có chunk đúng không | 70,0% | 68,0% | **76,0%** |
| Hit@5 | Top 5 có chunk đúng không | 84,0% | 74,0% | **88,0%** |
| Strict Recall@5 | Top 5 lấy đủ mọi chunk đúng chưa | 66,0% | 57,0% | **70,0%** |
| Strict Recall@10 | Top 10 lấy đủ mọi chunk đúng chưa | 77,0% | 77,0% | **82,0%** |
| MRR@5 | Chunk đúng nằm cao hay thấp trong top 5 | 0,612 | 0,590 | **0,708** |
| NDCG@5 | Chất lượng thứ tự xếp hạng | 0,541 | 0,506 | **0,603** |

**Chỉ số không đưa vào bảng chính:**

- **Sufficiency Recall:** mọi câu đều là EQUIVALENT nên Sufficiency Recall@k bằng đúng Hit@k.
- **Precision@1, MRR@1, NDCG@1:** đều bằng Hit@1.
- **Precision@k:** mỗi câu chỉ có 1–2 chunk đúng, nên Precision@5 tối đa chỉ đạt 40% kể cả khi truy hồi hoàn hảo. Số này dễ gây hiểu nhầm nên chỉ để ở phụ lục.

## 5. So sánh với báo cáo cũ (golden v1, 20 câu, reranker base)

| Chỉ số | v1: 20 câu, Rerank base | v2: 50 câu, Rerank base | v2: 50 câu, Rerank v2-m3 |
|---|---|---|---|
| Hit@1 | 60,0% | 50,0% | **62,0%** |
| Hit@3 | 80,0% | 68,0% | 76,0% |
| Hit@5 | 80,0% | 74,0% | **88,0%** |
| Strict Recall@5 | 60,0% | 57,0% | **70,0%** |
| Strict Recall@10 | 82,5% | 77,0% | 82,0% |
| MRR@5 | 0,683 | 0,590 | **0,708** |
| NDCG@5 | 0,560 | 0,506 | **0,603** |

Nhận xét:

- **Bộ v1 cho số đẹp hơn thực tế.** Phần lớn câu trong v1 xoay quanh cấp cứu và kỹ thuật dùng thuốc, là những chủ đề retriever làm tốt. Khi mở rộng lên 50 câu, reranker cũ giảm ở mọi chỉ số (ví dụ Hit@1 từ 60% xuống 50%).
- **Reranker mới bù lại được phần giảm đó.** Trên bộ khó hơn, v2-m3 bằng hoặc vượt v1 ở 4/7 chỉ số. Hai chỉ số còn thấp hơn một chút là Hit@3 (76% so với 80%) và Strict Recall@10 (82% so với 82,5%).

## 6. Phân tích

- **Vì sao reranker cũ làm kết quả kém đi:** `bge-reranker-base` được huấn luyện chủ yếu trên tiếng Anh và tiếng Trung. Với câu hỏi tiếng Việt theo giọng người bệnh, nó xếp lại 15 ứng viên kém hơn thứ tự RRF ban đầu. `bge-reranker-v2-m3` là mô hình đa ngôn ngữ (dựa trên bge-m3, cùng họ với embedder), nên hiểu tiếng Việt tốt hơn.
- **Điểm nghẽn còn lại nằm ở bước tìm ứng viên, không ở bước rerank:**
  - Sufficiency Recall@10 đã đạt 94%.
  - Các câu còn trượt thường do chunk đúng không lọt vào 15 ứng viên sau RRF. Reranker không thể đưa lên một chunk không có trong danh sách. Ví dụ: câu "Tôi chỉ xịt Ventolin mỗi khi khó thở…" trượt với cả hai reranker, vì router và BM25 không đưa được `GINA-P18-01` vào danh sách ứng viên.
  - Hướng cải thiện tiếp: mở rộng danh sách ứng viên, bổ sung từ đồng nghĩa và tên biệt dược cho BM25, hoặc cắt nhỏ các chunk dài gộp nhiều chủ đề.

## 6b. Thử nghiệm mở rộng truy vấn: HyPE và HyDE (không áp dụng)

Mục tiêu là thu hẹp khoảng cách giữa lời hỏi đời thường của người bệnh ("xịt Ventolin") và thuật ngữ trong tài liệu ("SABA đơn trị liệu"). Cả hai kỹ thuật đều chỉ được đưa vào hệ thống nếu IR tăng rõ. Nếu không tăng thì cũng không chạy RAGAS.

**Thiết lập**
- **Chia golden v2:**
  - **Dev:** TC01–TC20, dùng để chọn biến thể.
  - **Test:** TC21–TC50, chỉ dùng để báo cáo.
- **Model sinh:** `google/gemini-2.5-flash-lite`.
- **Nền so sánh:** Hybrid + Rerank v2-m3.
- **Rerank:** luôn chấm bằng câu hỏi gốc của người bệnh.
- **Tái lập:** script ở `scripts/` chưa có; số liệu chạy từ script thử nghiệm riêng. Câu HyPE được lưu ở `Data/hype_questions.json`, kèm `chunk_hash`, `model`, `prompt_version` để không phải sinh lại.

**HyPE** (Hypothetical Prompt Embeddings)
- **Cách làm:** lúc nhập tài liệu, sinh tối đa 5 câu hỏi giả định cho mỗi chunk.
- **Kết quả sinh:** 794 câu cho 192 chunk; 29 chunk mục lục hoặc bảng viết tắt được để rỗng.
- **Chi phí:** khoảng 0,02 USD cho toàn bộ, chỉ trả một lần.
- **Tích hợp:** HyPE là danh sách thứ 3 trong RRF. Thử 2 cách tính điểm chunk: lấy câu hỏi giống nhất (max) và lấy trung bình vector các câu hỏi (mean).

**HyDE** (Hypothetical Document Embeddings)
- **Cách làm:** mỗi câu hỏi được LLM viết một đoạn khoảng 80–120 từ theo văn phong tài liệu hướng dẫn.
- **Tích hợp:** thử 3 biến thể:
  - **Thay:** dùng vector đoạn giả định thay cho vector câu hỏi.
  - **Thêm:** thêm làm danh sách thứ 3 trong RRF.
  - **Mở rộng:** dense dùng vector trung bình của câu hỏi và đoạn giả định; BM25 chạy trên câu hỏi cộng đoạn giả định.

**Kết quả trên test (30 câu)**

| Chỉ số | Hybrid + Rerank (nền) | HyPE max | HyPE mean | HyDE thay | HyDE thêm | HyDE mở rộng |
|---|---|---|---|---|---|---|
| Hit@1 | 50,0% | 56,7% | 53,3% | 50,0% | 53,3% | 53,3% |
| Hit@3 | 63,3% | 63,3% | 70,0% | 70,0% | 63,3% | 70,0% |
| Hit@5 | 80,0% | 76,7% | 80,0% | 80,0% | 80,0% | 86,7% |
| Strict Recall@10 | 78,3% | 75,0% | 76,7% | 80,0% | 80,0% | 83,3% |
| MRR@5 | 0,596 | 0,628 | 0,623 | 0,611 | 0,614 | 0,642 |
| Chunk đúng trong 15 ứng viên | 90,0% | 90,0% | 93,3% | 93,3% | 93,3% | 100% |

Mọi biến thể trong bảng đều có Rerank v2-m3.

**Trên dev (20 câu),** không biến thể nào hơn nền ở Hit@1: nền đạt 80%, các biến thể đạt 75–80%. Biến thể tốt nhất trên dev là HyDE thay, với NDCG@5 0,717 so với 0,702 của nền.

**Kết luận: không áp dụng cả hai**
- **HyPE:** thay đổi nằm trong sai số, chỉ khoảng 1–2 câu trên 30. Hit@5 và Strict Recall@10 còn giảm, và tỉ lệ có chunk đúng trong 15 ứng viên không cải thiện.
- **HyDE thay** (biến thể chọn theo dev): trên test chỉ hơn nền khoảng 1–2 câu. Mỗi câu hỏi phải gọi thêm một lần LLM, mất p50 1,7 s, p95 2,2 s, tức câu có RAG chậm thêm gần 50% (hiện là 3,6 s). Đoạn giả định do LLM viết cũng có rủi ro sai y khoa.
- **HyDE mở rộng** cho kết quả tốt nhất trên test: 100% câu có chunk đúng trong 15 ứng viên, Strict Recall@10 đạt 83,3%. Nhưng trên dev nó lại kém nhất. Chọn biến thể này dựa trên test là "nhìn đề", nên chỉ ghi nhận làm hướng phát triển, cần một tập test độc lập để xác nhận.
- **Không chạy RAGAS** cho các biến thể này, vì không biến thể nào qua được cổng IR.

**Tổng kết các thử nghiệm cải tiến IR**

| Thử nghiệm | Kết quả | Áp dụng |
|---|---|---|
| Làm sạch và cắt lại chunk bằng Docling | Không tăng (Hit@1 theo trang: 40–45% so với 60%) | Không |
| HyPE | Không tăng rõ | Không |
| HyDE | Không tăng rõ, chậm thêm khoảng 1,7 s mỗi câu | Không |
| **Đổi reranker sang `bge-reranker-v2-m3`** | **Hit@1 50% → 62%, MRR@5 0,590 → 0,708** | **Có** |

## 7. Chi phí triển khai

| | bge-reranker-base | bge-reranker-v2-m3 |
|---|---|---|
| Số tham số | ~278M | ~568M |
| Độ chính xác số khi chạy | fp32 | fp16 trên GPU (fp32 trên CPU) |
| VRAM khi chạy cùng bge-m3 | vừa | khoảng 3,3 GB / 3,68 GB, vừa đủ |
| Độ trễ rerank | thấp hơn | cao hơn, mô hình lớn hơn khoảng 2 lần |

Phải chạy fp16: nạp v2-m3 ở fp32 cùng bge-m3 bị hết bộ nhớ (CUDA OOM) trên GPU 3,68 GB.

**Thay đổi trong mã nguồn:**

- `backend/src/core/config.py`: `RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"`.
- `backend/src/modules/knowledge/reranker.py`: model mặc định mới, nạp `torch_dtype=float16` khi chạy GPU.
- Quay lại model cũ: đặt biến môi trường `RERANKER_MODEL=BAAI/bge-reranker-base`.

## 8. Hạn chế

- **Quy mô nhỏ:** 50 câu, một người gán nhãn. Mỗi câu nặng 2 điểm phần trăm, nên chênh lệch dưới khoảng 4–6 điểm không đủ kết luận.
- **Câu hỏi do người viết:** 30 câu mới do người viết dựa trên nội dung hướng dẫn điều trị, không lấy từ hội thoại thật của người bệnh.
- **Chỉ đo truy hồi:** kết quả chỉ đánh giá bước truy hồi; chất lượng câu trả lời của LLM cần đánh giá riêng (RAGAS).

## Phụ lục: bảng đầy đủ (golden v2, 50 câu)

### Rerank mới (bge-reranker-v2-m3, fp16)

| Chỉ số | 1. Dense toàn kho | 2. Router Dense | 3. Router Hybrid | 4. + Rerank v2-m3 |
|---|---|---|---|---|
| Hit@1 | 38,0% | 44,0% | 50,0% | 62,0% |
| Hit@3 | 54,0% | 56,0% | 70,0% | 76,0% |
| Hit@5 | 68,0% | 70,0% | 84,0% | 88,0% |
| Sufficiency Recall@10 | 86,0% | 90,0% | 90,0% | 94,0% |
| Strict Recall@1 | 22,0% | 25,0% | 29,0% | 38,0% |
| Strict Recall@3 | 38,0% | 40,0% | 51,0% | 56,0% |
| Strict Recall@5 | 48,0% | 50,0% | 66,0% | 70,0% |
| Strict Recall@10 | 68,0% | 73,0% | 77,0% | 82,0% |
| Precision@3 | 22,7% | 24,0% | 30,0% | 32,0% |
| Precision@5 | 16,8% | 17,6% | 23,2% | 24,4% |
| MRR@3 | 0,453 | 0,497 | 0,580 | 0,683 |
| MRR@5 | 0,485 | 0,529 | 0,612 | 0,708 |
| NDCG@3 | 0,365 | 0,389 | 0,469 | 0,538 |
| NDCG@5 | 0,412 | 0,435 | 0,541 | 0,603 |

### Rerank cũ (bge-reranker-base, fp32)

| Chỉ số | 1. Dense toàn kho | 2. Router Dense | 3. Router Hybrid | 4. + Rerank base |
|---|---|---|---|---|
| Hit@1 | 38,0% | 44,0% | 50,0% | 50,0% |
| Hit@3 | 54,0% | 56,0% | 70,0% | 68,0% |
| Hit@5 | 66,0% | 68,0% | 84,0% | 74,0% |
| Sufficiency Recall@10 | 86,0% | 90,0% | 90,0% | 90,0% |
| Strict Recall@1 | 22,0% | 25,0% | 29,0% | 31,0% |
| Strict Recall@3 | 38,0% | 40,0% | 51,0% | 49,0% |
| Strict Recall@5 | 46,0% | 48,0% | 66,0% | 57,0% |
| Strict Recall@10 | 68,0% | 73,0% | 77,0% | 77,0% |
| Precision@3 | 22,7% | 24,0% | 30,0% | 28,0% |
| Precision@5 | 16,4% | 17,2% | 23,2% | 19,6% |
| MRR@3 | 0,453 | 0,497 | 0,580 | 0,577 |
| MRR@5 | 0,480 | 0,524 | 0,612 | 0,590 |
| NDCG@3 | 0,365 | 0,389 | 0,469 | 0,468 |
| NDCG@5 | 0,402 | 0,426 | 0,541 | 0,506 |

Cấu hình 1–3 chênh nhau rất ít giữa hai lần chạy (ví dụ Hit@5 Dense 66% so với 68%). Lý do là lần chạy v2-m3 nạp bge-m3 ở fp16 để vừa GPU, nên điểm vector lệch rất nhỏ. Bước rerank không bị ảnh hưởng.
