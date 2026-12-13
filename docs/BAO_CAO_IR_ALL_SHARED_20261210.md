# Đánh giá IR: tự gán kho bằng router, ALL thuộc cả hai kho

Ngày 10/12/2026. Thử nghiệm offline trước khi thay đổi luồng upload hoặc retriever production.

## Kết luận

**Chưa nên dùng nguyên QueryRouter để tự chốt kho cho chunk.** Trong phép thử này, cả bốn tổ hợp corpus/cấu hình đều giảm Hit@5, không có câu tăng Hit@5. Với cấu hình IR đã chọn trước `child50_blend`, bộ 192 giảm từ 46/50 xuống 44/50 (92% → 88%), bộ 203 giảm từ 44/50 xuống 43/50 (88% → 86%).

Cơ chế **ALL thuộc cả hai kho** vẫn thực hiện đúng về bộ lọc và chống trùng. Kết quả giảm không chứng minh cơ chế này sai: phép thử đồng thời tự gán lại toàn bộ kho bằng từ khóa. Bằng chứng hiện tại chỉ cho thấy chưa nên triển khai trọn phương án đó như phân loại tự động cuối cùng.

Hướng áp dụng: giữ nhãn cũ của corpus đang dùng; hỗ trợ ALL như một lựa chọn ở màn duyệt; router chỉ đề xuất nhãn cho tài liệu mới. Chưa bật mặc định gán kho tự động trước khi cải thiện phân loại và đo lại. Không đổi cấu hình IR để che phần giảm của lần thử này.

## Thiết lập

- Giữ nguyên nội dung, ID, thứ tự chunk và vector parent/child của hai corpus: old192 (192 chunk) và verified_pdf (203 chunk). Không ingest, không sửa DB hoặc vector gốc.
- Nhánh đối chứng `old_labels`: nhãn kho theo trang trước đây.
- Nhánh thử `router_shared_all`: áp dụng QueryRouter hiện có lên `section_title + newline + content`. Chỉ khớp nhóm cấp cứu → Kho 1; chỉ chăm sóc → Kho 2; khớp cả hai hoặc không nhóm nào → ALL.
- Chunk ALL được đưa vào cả tập ứng viên dense và chỉ mục BM25 của từng kho. Một ID/vector, không nhân bản chunk; tìm toàn bộ cũng chỉ xuất hiện một lần.
- Router câu hỏi giữ nguyên. Cố định hai cấu hình `baseline15` và `child50_blend`; không chọn lại cấu hình theo kết quả mới.
- BGE-M3 và bge-reranker-v2-m3 cùng revision benchmark trước, max length 1024. Dùng lại vector corpus và điểm rerank đã lưu; encode lại query, chấm bổ sung các cặp thiếu bằng model local trên CPU. Không gọi LLM/API.
- 50 câu golden cũ, split cố định 30 development / 20 validation. Validation đã từng được xem, không phải holdout mới.
- Relevance chính: COVER ≥ 0.5 từ bigram của gold cũ, giống phép đo trước. Có thêm exact-ID metrics từng câu cho bộ 192. Không có qrels đầy đủ để kết luận Recall@k, Precision@k, MAP hay nDCG thực.

## Phân bố nhãn đề xuất

| Corpus | Kho 1 | Kho 2 | ALL | ALL: cả hai nhóm | ALL: không khớp | Số chunk đổi nhãn |
|---|---:|---:|---:|---:|---:|---:|
| old192 | 27 | 59 | 106 | 43 | 63 | 130 |
| verified_pdf | 33 | 65 | 105 | 42 | 63 | 131 |

## Chỉ số trên toàn bộ 50 câu

| Corpus / cấu hình | Nhãn | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---|---:|---:|---:|---:|---:|
| old192/baseline15 | old_labels | 60% | 76% | 84% | 0.68467 | 88% |
| old192/baseline15 | router_shared_all | 54% | 72% | 78% | 0.63400 | 84% |
| old192/child50_blend | old_labels | 56% | 82% | 92% | 0.69633 | 98% |
| old192/child50_blend | router_shared_all | 56% | 76% | 88% | 0.67033 | 98% |
| verified_pdf/baseline15 | old_labels | 44% | 76% | 84% | 0.60700 | 92% |
| verified_pdf/baseline15 | router_shared_all | 46% | 74% | 82% | 0.60367 | 88% |
| verified_pdf/child50_blend | old_labels | 46% | 82% | 88% | 0.62733 | 100% |
| verified_pdf/child50_blend | router_shared_all | 46% | 80% | 86% | 0.62733 | 100% |

Candidate hit: tỷ lệ câu có ít nhất một ứng viên được proxy coi đúng trong pool trước rerank; không phải recall đầy đủ.

## Development / validation

| Corpus / cấu hình | Nhãn | Dev Hit@5 | Dev MRR@5 | Val Hit@5 | Val MRR@5 |
|---|---|---:|---:|---:|---:|
| old192/baseline15 | old_labels | 76.67% | 0.61056 | 95.00% | 0.79583 |
| old192/baseline15 | router_shared_all | 70.00% | 0.57611 | 90.00% | 0.72083 |
| old192/child50_blend | old_labels | 86.67% | 0.65389 | 100.00% | 0.76000 |
| old192/child50_blend | router_shared_all | 83.33% | 0.64944 | 95.00% | 0.70167 |
| verified_pdf/baseline15 | old_labels | 76.67% | 0.55056 | 95.00% | 0.69167 |
| verified_pdf/baseline15 | router_shared_all | 76.67% | 0.55611 | 90.00% | 0.67500 |
| verified_pdf/child50_blend | old_labels | 80.00% | 0.59556 | 100.00% | 0.67500 |
| verified_pdf/child50_blend | router_shared_all | 80.00% | 0.59556 | 95.00% | 0.67500 |

## Câu tăng/giảm Hit@5

| Corpus / cấu hình | Tăng | Giảm |
|---|---|---|
| old192/baseline15 | Không | TC02, TC03, TC09 |
| old192/child50_blend | Không | TC03, TC09 |
| verified_pdf/baseline15 | Không | TC09 |
| verified_pdf/child50_blend | Không | TC09 |

## Kiểm chứng và giới hạn

- Sai khác tái lập baseline so với final_eval: `[]`.
- Chương trình kiểm tra không có ID ứng viên trùng; tất cả chunk ALL hiện diện ở nhóm cả hai kho; tổng nhóm ALL bằng số chunk corpus.
- Hash nguồn chunk/vector/golden được lưu và kiểm tra không đổi sau chạy.
- Kết quả là tác động kết hợp của tự gán lại kho và chia sẻ ALL. Chưa tách được lợi ích riêng của chỉ thay bộ lọc ALL vì corpus gốc không có nhãn ALL.
- Bộ từ khóa vốn viết cho câu hỏi ngắn. Khi áp dụng lên đoạn tài liệu dài, nhiều đoạn khớp cả hai nhóm; số lượng ALL lớn không tự chứng minh nhãn đúng.
- Đây là đánh giá IR trước bước người quản trị duyệt. Chưa đo chất lượng nhãn chuyên gia, chất lượng câu trả lời, an toàn lâm sàng hoặc latency production.
- Kết quả dùng lại điểm cache và điểm bổ sung CPU; sai số số học giữa thiết bị có thể ảnh hưởng những cặp điểm sát nhau.

## Artifact và lệnh chạy

```bash
venv/bin/python Data/ir_pipeline_eval/20261210/all_shared/evaluate.py
```

Output mở chế độ tạo độc quyền; chạy lại cần thư mục đầu ra mới, không ghi đè kết quả đã có.

- [Kết quả tổng hợp được giữ trong gói bàn giao](../Data/ir_pipeline_eval/20261210/all_shared/summary.json)
- Audit nhãn từng chunk: `all_shared/labels.json` (artifact local, không đưa vào nhánh bàn giao).
- [Manifest nguồn/model](../Data/ir_pipeline_eval/20261210/all_shared/manifest.json)
- Điểm reranker bổ sung: `all_shared/additional_rerank_scores.json` (artifact local, không đưa vào nhánh bàn giao).

## Chẩn đoán cụ thể

- **TC09 (tự dừng thuốc duy trì):** chunk gold `CHK-BYT_1851-P21-03` bị đổi từ Kho 2 sang Kho 1 chỉ vì khớp từ “đợt cấp”, không khớp nhóm chăm sóc. Câu hỏi được router đưa vào Kho 2, nên chunk này bị loại khỏi tập tìm kiếm. Đây là bằng chứng việc bê bộ từ khóa câu hỏi sang nội dung tài liệu có thể gán sai kho.
- **TC03 (xử trí cơn hen tại nhà):** các chunk gold của bộ 192 chuyển sang ALL, vẫn được phép tìm từ Kho 1, nhưng không còn nằm trong top 5 với `child50_blend`. Top 5 thay đổi khi mở rộng tập tìm kiếm; không phải mọi ca giảm đều do mất quyền truy xuất chunk.
- **TC02:** mất Hit@5 ở baseline15 nhưng vẫn có đáp án top 5 ở child50_blend. Pool nhỏ nhạy hơn với tập ứng viên mở rộng trong ca này.

Các nhận xét trên dựa trên audit nhãn và top 5 đã lưu; chưa đánh giá thủ công mức liên quan của toàn bộ các đoạn mới được đưa vào.

> Gói Git bàn giao đã lược bỏ artifact trung gian và dữ liệu sinh ra. Báo cáo này ghi nhận lần chạy lịch sử; các đường dẫn local và lệnh benchmark lịch sử có thể cần artifact ngoài nhánh. Xem [phạm vi gói bàn giao](../Data/ir_pipeline_eval/README_HANDOFF.md).
