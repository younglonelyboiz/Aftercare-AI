# Báo cáo thực nghiệm PDF → IR: B0 và E1–E8

Ngày: **11/12/2026**. Thực hiện theo [TARGET_PIPELINE_PDF_DEN_IR.md](TARGET_PIPELINE_PDF_DEN_IR.md), giai đoạn A–B (offline). Chưa tích hợp vào service đang phục vụ.

## 1. Kết luận

| | Cấu hình | Thay đổi so với baseline15 | Hit@1 | Hit@3 | Hit@5 | MRR@5 | IR p95 (GPU) |
|---|---|---|---:|---:|---:|---:|---:|
| Mốc | `B0` baseline15 | — | 60% | 76% | 84% | 0,6847 | 878 ms |
| **Khuyến nghị** | `E4b_cc_75` | Đổi RRF → Convex Combination α=0,75 | **64%** | 76% | **90%** | **0,7223** | 887 ms |
| Phương án nhanh | `E8_d2q_cc_k10` | CC 0,75 + Contextual BM25 + Doc2Query BM25, **rerank 10** | **64%** | **80%** | **90%** | **0,7220** | **662 ms (−25%)** |

- `E4b_cc_75` đạt cả bốn ngưỡng nghiệm thu ở mục 7 của target. Kết quả: +3 câu Hit@5 (TC23, TC25, TC50), +2 câu Hit@1 (TC39, TC50), **không có câu nào bị giảm**, TC09 vẫn ở hạng 1. Cấu hình này chỉ thay hàm fusion: không cần embed lại, không gọi LLM, không đổi corpus hay nhãn kho, và độ trễ ngang baseline.
- `E8_d2q_cc_k10` cũng đạt ngưỡng và nhanh hơn 25% vì chỉ rerank 10 đoạn, nhưng mất Hit@1 ở TC11. Cấu hình này cần sinh câu hỏi bằng LLM lúc nhập tài liệu (`Data/hype_questions.json`, Gemini 2.5 Flash Lite), nên phải thêm bước này vào pipeline upload.
- Thêm Contextual BM25 vào CC (`E8_alg_k15`) **không tăng chất lượng**: kết quả giống hệt `E4b_cc_75`. Không cần đưa vào nếu chưa có thêm bằng chứng.
- Bộ đọc PDF mới (`E1`, 178 chunk) **kém hơn** baseline: Hit@1 46%, MRR 0,584, mất TC09. **Giữ corpus 192.**

**Cần thận trọng:** mức chênh chỉ là 2–3 câu trên 50. α được chọn trong {0,5; 0,65; 0,75} theo MRR trên tập development; tập validation (20 câu) cũng tăng (Hit@1 70→80%, MRR 0,796→0,858). Bộ 50 câu đã được xem nhiều lần, không phải holdout độc lập. Trước khi đưa vào production cần có tập câu hỏi mới được rà soát độc lập.

## 2. Thiết lập

- Golden: `Data/golden_dataset_v2.json`, 50 câu, split 30 dev / 20 val (`20261210/final_eval/split.json`).
- Model: `BAAI/bge-m3` @`5617a9f6`, `BAAI/bge-reranker-v2-m3` @`953dc6f6`, max_seq_len 1024.
- Mặc định: candidate_k=15 mỗi nhánh, rerank_k ≤ 15, top 5, QueryRouter chọn kho cứng (hard routing).
- Relevance: COVER ≥ 0,5 so với gold của chunk cũ (với corpus 192, kết quả trùng khớp với đánh giá theo đúng chunk_id).
- SHA-256 của hai file vector gốc được kiểm tra trước và sau khi chạy, đều bằng `738b9539…c822ad`: **không bị thay đổi**.

## 3. Chất lượng toàn bộ thực nghiệm (all50, rerank ≤ 15)

| Mã | Nội dung | H@1 | H@3 | H@5 | MRR@5 | Cand | +H5/−H5 | +H1/−H1 |
|---|---|---:|---:|---:|---:|---:|---|---|
| B0 | baseline15 (tái lập khớp số đã công bố) | 60 | 76 | 84 | 0,6847 | 88 | — | — |
| B0′ | Không định tuyến (ALL) | 56 | 74 | 80 | 0,6507 | 86 | 0/2 | 0/2 |
| E1 | PDF có cấu trúc v2 (178 chunk) + baseline15 | 46 | 70 | 78 | 0,5837 | 80 | 1/4 | 3/10 |
| E2a | Contextual BM25 | 60 | 76 | 84 | 0,6847 | 88 | 0/0 | 0/0 |
| E2 | Contextual BM25 + Dense | 62 | 76 | 86 | 0,6967 | 88 | 1/0 | 1/0 |
| E3a | Doc2Query trong BM25 | 64 | 80 | 88 | 0,7280 | 92 | 2/0 | 2/0 |
| E3b | HyPE dense, min_cos 0,6 | 62 | 78 | 90 | 0,7160 | 94 | 3/0 | 1/0 |
| E4a | RRF k=20 | 60 | 76 | 84 | 0,6847 | 88 | 0/0 | 0/0 |
| E4b | **CC α=0,75** | **64** | 76 | **90** | 0,7223 | 94 | 3/0 | 2/0 |
| E5 | Nội suy CE + stage-1, λ=0,15 | 60 | 74 | 86 | 0,6903 | 88 | 1/0 | 2/2 |
| E6 | Định tuyến mềm (soft prior) | 56 | 74 | 80 | 0,6507 | 86 | 0/2 | 0/2 |
| E7a | Tự gán kho bằng QueryRouter cũ | 54 | 72 | 78 | 0,6340 | 84 | 0/3 | 0/3 |
| E7b | Tự gán kho theo cấu trúc mục | 58 | 76 | 82 | 0,6707 | 88 | 0/1 | 0/1 |
| E8 | CC + Ctx BM25 + D2Q, rerank 10 | 64 | 80 | 90 | 0,7220 | 92 | 3/0 | 3/1 |

Số liệu chi tiết từng biến thể (40 cấu hình, gồm dev/val): `Data/ir_pipeline_eval/20261211_experiments/experiments_summary.json`.

Nhận xét theo nhánh:
- **Fusion (E4)** là nơi có lợi rõ nhất: CC giữ được độ lớn điểm cosine/BM25, đưa thêm đáp án vào pool (Cand 88→94%).
- **Doc2Query/HyPE (E3)** giúp thu hẹp khoảng cách giữa ngôn ngữ người bệnh và thuật ngữ phác đồ, nhưng cộng thêm lên CC thì lợi ích không cộng dồn được.
- **E5, E6, E7 đều không có lợi.** Định tuyến mềm làm giảm chất lượng. Tự gán kho vẫn kém nhãn thủ công; bộ gán theo cấu trúc (E7b) giữ được TC09 nhưng vẫn −1 câu. **Giữ nhãn kho cũ + hard routing.**
- **E1:** tiêu chí COVER so với gold của chunk cũ có thể làm thiệt cho cách chia chunk mới, nhưng mức giảm (−10 câu Hit@1, mất TC09) quá lớn để giải thích chỉ bằng thiên lệch này. Cần tập relevance gán theo trang/nội dung trước khi đánh giá lại extractor.

## 4. Độ trễ

Đo bằng `run_latency_best.py`: model đã warm, **không dùng cache** vector hay điểm rerank, 3 lượt × 50 câu, đảo thứ tự cấu hình ở các lượt lẻ (150 mẫu/cấu hình). Phần cứng: RTX 3050 Laptop 4 GB, fp16, torch 2.14.1+cu126, batch rerank 4.

| Cấu hình | Tổng p50 | Tổng p95 | Rerank p50 | Embed p50 | Retrieve p50 | Fusion p50 |
|---|---:|---:|---:|---:|---:|---:|
| B0 baseline15 | 708 | 878 | 684 | 26 | 2,4 | 0,03 |
| E4b CC 0,75 k15 | 716 | 887 | 678 | 25 | 2,5 | 0,07 |
| E8 CC + Ctx k15 | 722 | 877 | 688 | 25 | 2,5 | 0,08 |
| E8 CC + Ctx k10 | 512 | 660 | 484 | 23 | 2,4 | 0,08 |
| E8 CC + D2Q k15 | 681 | 875 | 643 | 24 | 2,6 | 0,08 |
| E8 CC + D2Q k10 | 500 | 662 | 473 | 24 | 2,6 | 0,08 |

Đơn vị: ms. Cold start: tải embedder 7,3 s, tải reranker 6,3 s.

- **Reranker chiếm khoảng 95% độ trễ.** Đổi fusion gần như không tốn thêm thời gian (< 0,1 ms). Muốn nhanh hơn thì chỉ có cách giảm rerank_k.
- Đây là số đo trên GPU laptop, fp16. **Chưa phải phần cứng phục vụ.** Nếu máy chủ chạy CPU thì phải đo lại ở đó; lần chạy thử trên CPU (fp32, 6 luồng) chậm hơn khoảng một bậc độ lớn.
- fp16 chỉ dùng cho phép đo độ trễ. Chất lượng ở mục 3 tính bằng điểm rerank fp32 đã lưu.

## 5. Đề xuất bước tiếp theo

1. ~~Tích hợp CC α=0,75 vào `PgVectorRetriever`~~ **Đã làm** (nhánh `feat/ir-cc-fusion-prefilter`): bật bằng `IR_FUSION=cc`, α qua `IR_CC_ALPHA` (mặc định 0,75), mặc định vẫn RRF. Unit test: `backend/tests/modules/knowledge/test_fusion_prefilter.py`.
2. Đo độ trễ trên máy chủ thực tế với cùng script (`IR_DEVICE=cpu|cuda`).
3. Xây tập câu hỏi mới được rà soát độc lập trước khi chốt α hoặc bật D2Q.
4. Chưa thay extractor hay corpus. Lọc trước theo chunk đã duyệt (`allowed_ids`, áp cho cả dense và BM25 trước top-k) **đã làm** trong `knowledge.service.search`. Upload staging, cổng duyệt và rollback đã làm, xem mục 7.

## 6. Artifact

- `Data/ir_pipeline_eval/20261211_experiments/experiments_summary.json`, `experiments_full_per_query.json`: chất lượng (phiên trước).
- `Data/ir_pipeline_eval/20261211_experiments/latency_best_configs_cuda.json`: chất lượng tái lập, độ trễ, môi trường, SHA.
- `Data/ir_pipeline_eval/20261211_experiments/scripts/`: harness `run_all_experiments.py`, `run_e1_pdf.py`, `run_latency_best.py` (đo độ trễ), `check_cover.py`, `eval_production_retriever.py`. Đã nằm trong repo, chạy lại được.

## 7. Giai đoạn C: tích hợp (nhánh `feat/ir-cc-fusion-prefilter`)

| Yêu cầu target | Cách làm | File |
|---|---|---|
| Upload xong chờ duyệt, không tự hiện | `process_upload` để bản mới ở `NHAP` / `XONG`; bản cũ vẫn `DA_DUYET` | `knowledge/service.py` |
| Chỉ người có quyền mới kích hoạt | `POST /admin/knowledge/documents/{ma}/approve`, chỉ `quan_tri_vien`; ghi `nguoi_duyet`, `duyet_luc` | `service.py`, `router.py` |
| Index đầy đủ trước khi chuyển phiên bản | `repository.index_problems`: có chunk, mọi chunk có vector, mã băm liên kết khớp nội dung; nếu thiếu thì 422 và bản cũ vẫn phục vụ | `repository.py` |
| Sửa nội dung thì làm mới index | `PUT /chunks/{id}/content`: chỉ cho bản chưa hiện; embed lại, cập nhật mã băm liên kết, nạp lại BM25 | `service.py`, `router.py` |
| Rollback | `POST /admin/knowledge/rollback` kích hoạt bản `HET_HIEU_LUC` được duyệt gần nhất; nút “Hiện” trên bản cũ cũng dùng được | `service.py` |
| Không trộn phiên bản | `approved_chunk_ids` chỉ lấy chunk thuộc tài liệu `DA_DUYET`; mỗi khoá tối đa một bản `DA_DUYET` | `repository.py` |
| Lọc chưa duyệt trước top-k | `allowed_ids` áp cho dense (SQL `chunk_id = ANY`) và BM25 (mask trước argsort) | `retriever.py`, `pgvector_store.py`, `bm25.py` |
| Khử trùng, output IR | Bỏ đoạn trùng nội dung sau rerank, cắt sau khi bỏ trùng nên vẫn đủ top_k; thêm `rank`, `pdf_pages`, `document_version` | `retriever.py` |
| UI duyệt | Trạng thái “Chờ duyệt”, nút Duyệt (có xác nhận), Quay lại bản trước, Sửa nội dung cho bản chưa hiện | `frontend/src/components/Auth/AdminKnowledge.jsx` |

**Chưa thay cấu hình phục vụ:** fusion mặc định vẫn RRF; CC chỉ bật khi đặt `IR_FUSION=cc`. Corpus 192 và nhãn kho giữ nguyên.

**Gán kho khi upload:** vẫn dùng dải trang admin nhập (không bắt buộc), trang không nhập vào Kho 2, admin sửa từng đoạn khi xem trước. Không bật tự gán kho bằng router vì phép đo ở mục 3 của target cho thấy Hit@5 giảm 84% → 78% và lỗi TC09.

**Chia chunk khi upload (12/12/2026):** mặc định đổi từ Docling HybridChunker sang `verified_docling` = Docling đọc từng trang + bộ chia theo trang của corpus 192 (`page_chunker.py`). Lý do: trên BYT+GINA cách này đạt Hit@5 84% (ngang 192), HybridChunker 78%. `KNOWLEDGE_PDF_EXTRACTOR=docling` để quay lại cách cũ. Thiếu tesseract hoặc gặp trang toàn ảnh thì không còn làm hỏng cả lần tải, chỉ gắn cảnh báo cho người duyệt. PDF BYT 48 trang ra 90 chunk; thời gian: CPU 694 s, GPU RTX 3050 47 s.

**Kiểm thử:** toàn bộ backend 331 đạt, 1 bỏ qua, gồm `tests/integration/test_knowledge_upload.py` (9/9) chạy trên Postgres pgvector (Docker). Hai lỗi cũ trong `test_quality_pdf.py` là lỗi của test (đọc file không chỉ định UTF-8 trên Windows; so chuỗi có xuống dòng trong ô bảng), đã sửa. Bộ chia theo trang tái tạo đúng 192 chunk gốc. Frontend: `vite build` đạt, chưa có test UI cho màn duyệt.

**Còn mở trước khi đổi cấu hình phục vụ:**
1. Đo độ trễ trên máy chủ phục vụ (`run_latency_best.py`, `IR_DEVICE=cpu|cuda`).
2. Tập câu hỏi mới được rà soát độc lập để xác nhận CC α=0,75 (hiện mới cải thiện trên benchmark cũ).
3. Thử tay trên web: upload PDF ngắn → xem trước → duyệt → hỏi chatbot → rollback.

## 8. Bổ sung 12/12/2026: tách riêng Doc2Query

Script `Data/ir_pipeline_eval/20261212_d2q/run_d2q.py`, kết quả `d2q_results.json`. Cùng harness, corpus 192, hard routing, câu hỏi D2Q lấy từ `Data/hype_questions.json` (Gemini 2.5 Flash Lite, 794 câu cho 163/192 đoạn, chỉ thêm vào BM25). SHA vector gốc được kiểm tra trước và sau, không thay đổi.

| Cấu hình | Rerank | H@1 | H@3 | H@5 | MRR@5 | Cand | Câu giảm so với B0 |
|---|---:|---:|---:|---:|---:|---:|---|
| B0 RRF | 15 | 60 | 76 | 84 | 0,6847 | 88 | — |
| B0 RRF (cấu hình production CPU) | 10 | 60 | 78 | 86 | 0,6957 | 86 | 0 |
| RRF + D2Q | 15 | 64 | 80 | 88 | 0,7280 | 92 | 0 |
| **RRF + D2Q** | **10** | **64** | **82** | **90** | **0,7370** | 92 | **0** |
| CC 0,75 | 15 | 64 | 76 | 90 | 0,7223 | 94 | 0 |
| CC 0,75 | 10 | 60 | 74 | 88 | 0,6887 | 88 | 1 (TC06) |
| CC 0,75 + D2Q | 15 | 64 | 78 | 88 | 0,7210 | 94 | 0 |
| CC 0,75 + D2Q | 10 | 64 | 80 | 90 | 0,7220 | 92 | 0 |

- D2Q cải thiện so với cấu hình production (RRF k10): +2 câu Hit@1 (TC37, TC50), +2 câu Hit@5 (TC23, TC50), không câu nào giảm. Kiểm định McNemar p = 0,5, **chưa có ý nghĩa thống kê**.
- RRF + D2Q ở k10 tương đương CC k15 về Hit@5 và MRR, nhưng rerank ít hơn (10 so với 15) nên nhanh hơn khoảng 30% theo số đo ở mục 4. CC giảm chất lượng khi rerank 10 (mất TC06). D2Q không giảm. Gộp CC với D2Q không làm tăng thêm.
- Kiểm tra rò rỉ: prompt sinh câu hỏi chỉ thấy nội dung đoạn. Độ trùng bigram Jaccard cao nhất giữa câu sinh và câu golden là 0,32, không câu nào ≥ 0,5.
- Chi phí: cần gọi LLM một lần cho mỗi đoạn khi nhập tài liệu, và chỉ số BM25 lớn hơn. Câu hỏi sinh ra là dữ liệu chỉ mục, không hiển thị cho người bệnh.

## 9. Bổ sung 12/12/2026: cách cũ (corpus 192) so với đường upload hiện tại

Script `Data/ir_pipeline_eval/20261212_old_vs_upload/run_compare.py`, kết quả `compare_results.json`, corpus `upload_corpus_chunks.json`. Đường upload = `extract_chunks()` mặc định (`verified_docling`) trên PDF BYT và GINA, nhãn kho theo đúng dải trang của corpus 192: BYT 90 + GINA 118 = 208 chunk. Cùng 50 câu, bge-m3, reranker, router. Chấm theo 3 tiêu chí: **cover** (tiêu chí cũ), **contain** (chunk chứa ≥ 50% bigram của gold), **page** (cùng tài liệu và có chung trang PDF với gold, ít thiên lệch nhất giữa hai cách chia).

| Corpus | Cấu hình | Page H@1 | Page H@3 | Page H@5 | Page MRR | Cover H@5 | Contain H@5 |
|---|---|---:|---:|---:|---:|---:|---:|
| 192 cũ | RRF k15 | 64 | 78 | 84 | 0,717 | 84 | 84 |
| 208 upload | RRF k15 | 62 | **86** | **88** | **0,734** | 88 | 76 |
| 192 cũ | RRF k10 (production CPU) | **64** | 80 | **86** | **0,727** | 86 | 86 |
| 208 upload | RRF k10 | 60 | 82 | 82 | 0,700 | 76 | 72 |
| 192 cũ | CC 0,75 k15 | **68** | 80 | **90** | **0,758** | 90 | 90 |
| 208 upload | CC 0,75 k15 | 64 | 84 | 86 | 0,735 | 86 | 78 |

- Theo tiêu chí trang, ở rerank 15 hai cách **ngang nhau** (upload hơn ở H@3/H@5, kém 1 câu H@1). Ở rerank 10, cấu hình CPU của production, upload **kém hơn** (H@5 82 so với 86, MRR 0,700 so với 0,727).
- Cấu hình tốt nhất vẫn là corpus 192 + CC.
- Contain thấp hơn ở upload: chunk upload thường nhỏ hơn hoặc lệch ranh giới so với gold cũ, nên khó chứa ≥ 50% đoạn gold. Đây là thiên lệch của tiêu chí, không hẳn là đọc sai.
- Kết luận: giữ corpus 192 đang phục vụ. Đường upload dùng được cho tài liệu mới, chất lượng gần tương đương ở rerank 15 nhưng chưa bằng ở rerank 10. Chênh lệch chỉ 1–3 câu trên 50, chưa có ý nghĩa thống kê.

## 10. Bổ sung 12/12/2026: quét cấu hình giai đoạn 1 (nhập tài liệu)

Script `Data/ir_pipeline_eval/20261212_stage1/run_stage1.py`, kết quả `stage1_results.json`. Docling chạy một lần (`page_records.json`), sau đó chia lại theo từng biến thể. RRF, chấm theo trang (page). Reranker chạy GPU fp32 (`IR_RERANK_DEVICE=cuda`), điểm khớp cache fp32 cũ: `old192` tái lập đúng số của mục 9.

| Biến thể | Chunk | k15 H@1 / H@5 / MRR | k10 H@1 / H@5 / MRR |
|---|---:|---|---|
| Corpus 192 gốc | 192 | 64 / 84 / 0,717 | **64 / 86 / 0,727** |
| 192 + kho kép theo chuyên gia | 192 | 64 / 84 / 0,717 (không đổi) | 64 / 86 / 0,727 (không đổi) |
| Upload, 800 ký tự | 282 | 60 / 88 / 0,702 | 60 / 84 / 0,692 |
| **Upload, 1200 ký tự (mặc định)** | 208 | 62 / 88 / **0,734** | 60 / 82 / 0,700 |
| Upload, 1600 ký tự | 159 | 56 / 88 / 0,677 | 58 / 90 / 0,695 |
| Upload, 2000 ký tự | 148 | 64 / 86 / 0,711 | 64 / 86 / 0,710 |
| Upload 1200 + sửa lỗi chữ kiểu cũ | 208 | giống 1200 | giống 1200 |
| Upload 1200 + kho kép theo chuyên gia | 208 | 60 / 86 / 0,714 | 58 / 80 / 0,680 |

- **1200 ký tự là kích thước tốt nhất** (MRR cao nhất ở k15); không đổi. Chunk nhỏ hơn làm giảm H@1; chunk lớn hơn tăng H@5 nhưng giảm thứ hạng. Lưu ý: tiêu chí page có lợi cho chunk lớn.
- **Sửa lỗi chữ kiểu cũ không có tác dụng** trên text mới; giữ tắt.
- **Kho kép theo chuyên gia không giúp**: không đổi trên 192, kém 1 câu trên upload. Giữ nhãn đơn.
- **Đọc PDF không thiếu nội dung:** 100% đoạn gold có ≥ 90% từ xuất hiện trong text upload của đúng trang. Độ dài text upload/gốc: trung vị 1,01. Khác biệt còn lại là định dạng (cấp tiêu đề, dòng trống) làm lệch ranh giới đoạn. Chênh lệch ở k10 (1–3 câu) nằm trong mức nhiễu của 50 câu.
- Cải thiện đã có số đo ủng hộ duy nhất cho giai đoạn 1 là làm giàu chỉ mục bằng D2Q (mục 8).

## 11. Bổ sung 12/12/2026: D2Q trên tài liệu upload

Code: `backend/src/modules/knowledge/ingest/doc2query.py` (prompt v1 như `Data/hype_questions.json`). Sinh câu hỏi khi upload (`KNOWLEDGE_D2Q`) và đưa vào BM25 (`IR_D2Q`) **mặc định bật** từ 12/12/2026; đặt `=0` để tắt. Nếu LLM lỗi 5 lần liên tiếp ngay từ đầu, ngừng gọi cho các đoạn còn lại để không chờ timeout. Corpus 192 đã nạp 794 câu hỏi vào database bằng `backend/scripts/load_d2q_questions.py`. Câu hỏi lưu ở `metadata.d2q_questions`, admin xem và xoá ở màn duyệt (chỉ bản chưa hiện). Lỗi LLM không làm hỏng lần nhập.

Sinh cho corpus upload 208 đoạn (`20261212_stage1/upload_d2q_questions.json`): Gemini 2.5 Flash Lite qua OpenRouter, 174/208 đoạn có câu hỏi, 848 câu, 65 s. Đánh giá: `eval_d2q.py`, kết quả `d2q_upload_results.json`.

| Corpus | Rerank | Page H@1 | H@3 | H@5 | MRR | Cover H@5 |
|---|---:|---:|---:|---:|---:|---:|
| 192 | 10 | 64 | 80 | 86 | 0,727 | 86 |
| 192 + D2Q | 10 | **68** | **84** | **90** | **0,766** | 90 |
| Upload 208 | 10 | 60 | 82 | 82 | 0,700 | 76 |
| **Upload 208 + D2Q** | 10 | 64 | **86** | **88** | **0,747** | 86 |
| 192 | 15 | 64 | 78 | 84 | 0,717 | 84 |
| 192 + D2Q | 15 | 68 | 82 | 88 | 0,761 | 88 |
| Upload 208 | 15 | 62 | 86 | 88 | 0,734 | 88 |
| Upload 208 + D2Q | 15 | 62 | 86 | 88 | 0,734 | 88 (không đổi) |

- Ở rerank 10 (production CPU), D2Q xoá khoảng cách giữa upload và corpus gốc: MRR upload 0,700 → 0,747, cao hơn corpus 192 không D2Q (0,727).
- Ở rerank 15, D2Q không đổi kết quả trên upload; pool 15 đã đủ rộng.
- D2Q có ích trên cả hai corpus, không câu nào mất Hit@5 theo tiêu chí trang. Vẫn là 2–4 câu trên 50, cần tập độc lập để xác nhận.
- Lúc thực nghiệm, API key OpenRouter hết hạn và model Gemini dự phòng `gemini-2.5-flash` đã ngừng cho người dùng mới; key đã được thay. Model dự phòng trong `.env` cần cập nhật.
