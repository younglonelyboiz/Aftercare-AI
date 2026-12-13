# Kiểm tra đọc PDF và so sánh chunking — 2026-12-09

## Kết luận

Có lỗi trước bước chunking: vừa lỗi cấu trúc bảng, vừa lỗi lấy chữ từ PDF. Thử nghiệm chunking mới đã chạy thực tế và chưa chứng minh được lợi ích đủ để thay 192 chunk cũ. Các điểm retrieval dưới đây là proxy COVER dựa trên nhãn cũ, không phải độ chính xác y khoa hay benchmark độc lập.

## Lỗi đã đối chiếu với ảnh PDF

- **BYT, trang PDF 15:** bảng trong ảnh có đầy đủ mục thứ tư “Giới hạn bất kỳ hoạt động nào do hen?”. Câu này có trong text PDFium nhưng không có trong toàn bộ corpus cũ và corpus Docling đã lưu. Bảng Markdown còn bị xáo trộn các dòng/cột. Đây là lỗi trích xuất/biểu diễn bảng; chunker không tự khôi phục được nội dung bị mất.
- **BYT, trang PDF 42:** ảnh hiện “Xác định nguyên nhân đợt cấp”, nhưng PDFium và hai corpus chỉ có phần thiếu chữ X. Điều này cho thấy text trích xuất có thể khác chữ nhìn thấy trên trang. Chưa xác định sâu nguyên nhân font/encoding; không tự sửa hàng loạt bằng suy đoán.
- Ảnh đối chiếu: [trang 15](byt_1851_p15.png), [trang 42](byt_1851_p42.png). Dữ liệu kiểm tra: [extraction_audit.json](extraction_audit.json), [pdf_text.json](pdf_text.json).
- Đã trích text toàn bộ 99 trang (BYT 48, GINA 51), nhưng chỉ kiểm tra bằng mắt các trang nêu trên. Không khẳng định đã kiểm định ngữ nghĩa của toàn bộ tài liệu. Tỷ lệ trùng bigram trong audit chỉ là chỉ báo chênh lệch text; bỏ header/footer và đổi thứ tự đọc cũng ảnh hưởng tỷ lệ đó.

## Phương pháp thử nghiệm

1. Giữ nguyên 192 chunk cũ làm baseline; giữ 282 chunk Docling đã lưu làm đối chiếu bổ sung. Không chạy lại bộ trích xuất Docling.
2. Hai biến thể của tôi dùng cùng page JSON và cùng hàm làm sạch của pipeline cũ: chia theo heading/đoạn/câu, ngân sách 400 hoặc 512 token bge-m3, lặp heading và cho phép overlap nguyên đơn vị tối đa 64 token khi còn đủ chỗ. Giữ nguyên bảng và câu quá dài; ngân sách không phải giới hạn cứng. Giữ trang, kho và safety tier để không trộn nhãn.
3. Mọi token của từng trang sau bước làm sạch phải xuất hiện đúng thứ tự và đủ số lần trong chuỗi chunk đầu ra. Cho phép thêm heading/overlap. Kiểm tra nguyên vẹn block bảng riêng. Kiểm tra này không chứng minh text đầu vào đúng với PDF.
4. Mọi cấu hình dùng bge-m3 dense top15 + BM25 unigram/bigram top15 → RRF k=60 top15 → bge-reranker-v2-m3, batch4. Embedding max length 1024; FP16 trên GPU. Cấu hình được xáo thứ tự theo từng câu (seed42).
5. Chạy 50 câu hiện có, hai chế độ ALL và keyword router production. Lưu 400 kết quả câu/cấu hình/chế độ. Không sửa câu hỏi, đáp án hoặc gán thêm nhãn gold bằng LLM.
6. Docling thiếu provenance đủ trang nên chỉ gán kho theo trang đầu như metadata hiện có. Đây là giới hạn của phép thử routing, không phải giải pháp cho chunk xuyên trang.

## Kết quả COVER 0,5

Một ứng viên được coi là liên quan khi ít nhất 50% bigram của ứng viên nằm trong hợp bigram các chunk gold cũ. Một đoạn ngắn không chứa đáp án vẫn có thể được tính đúng. Tất cả số đo phải được hiểu trong giới hạn này.

### Không định tuyến kho

| Cấu hình | Số chunk | Hit@1 | Hit@5 | MRR@5 | Trung bình ms | P95 ms |
|---|---:|---:|---:|---:|---:|---:|
| Cũ (page-aware) | 192 | 56.0% | 80.0% | 0.652 | 411 | 498 |
| Docling đã lưu | 282 | 50.0% | 72.0% | 0.578 | 249 | 290 |
| Thử nghiệm cấu trúc 400 token | 347 | 56.0% | 78.0% | 0.647 | 276 | 330 |
| Thử nghiệm cấu trúc 512 token | 327 | 54.0% | 74.0% | 0.619 | 302 | 358 |

### Có keyword router hiện tại

| Cấu hình | Số chunk | Hit@1 | Hit@5 | MRR@5 | Trung bình ms | P95 ms |
|---|---:|---:|---:|---:|---:|---:|
| Cũ (page-aware) | 192 | 60.0% | 84.0% | 0.686 | 411 | 498 |
| Docling đã lưu | 282 | 54.0% | 72.0% | 0.603 | 248 | 289 |
| Thử nghiệm cấu trúc 400 token | 347 | 58.0% | 78.0% | 0.662 | 273 | 330 |
| Thử nghiệm cấu trúc 512 token | 327 | 54.0% | 74.0% | 0.622 | 301 | 357 |

Latency gồm encode query + tìm kiếm trong bộ nhớ + rerank sau warm-up; không có SQL, network, lọc tài liệu duyệt, sinh câu trả lời hay cache. Mỗi cặp câu/cấu hình/chế độ đo một lần; encode query đo một lần rồi dùng chung giữa các cấu hình. P95 là mô tả 50 mẫu, không phải kiểm định tải production.

### Độ nhạy theo ngưỡng — Hit@5 không routing

| Cấu hình | COVER 0,3 | COVER 0,5 | COVER 0,7 |
|---|---:|---:|---:|
| Cũ (page-aware) | 82.0% | 80.0% | 80.0% |
| Docling đã lưu | 82.0% | 72.0% | 62.0% |
| Thử nghiệm cấu trúc 400 token | 84.0% | 78.0% | 76.0% |
| Thử nghiệm cấu trúc 512 token | 86.0% | 74.0% | 74.0% |

### So sánh cặp với baseline, có router

| Cấu hình | Thắng / thua / hòa (Hit@5) | Chênh lệch | Bootstrap 95% |
|---|---:|---:|---:|
| Docling đã lưu | 2 / 8 / 40 | -12.0% | [-24.0%, +0.0%] |
| Thử nghiệm cấu trúc 400 token | 3 / 6 / 41 | -6.0% | [-18.0%, +6.0%] |
| Thử nghiệm cấu trúc 512 token | 1 / 6 / 43 | -10.0% | [-20.0%, +0.0%] |

Bootstrap ghép cặp 10.000 mẫu trên 50 câu, seed42. Đây là khoảng bất định cho proxy trên tập câu hiện có; không sửa được thiên lệch nhãn và không đại diện chắc chắn cho câu hỏi người dùng thật.

## Quan sát về chunk mới

| Cấu hình | Dưới 200 ký tự | Vượt ngân sách token |
|---|---:|---:|
| Cũ (page-aware) | 11 | không đo trong kiểm tra này |
| Docling đã lưu | 43 | không đo trong kiểm tra này |
| Thử nghiệm cấu trúc 400 token | 92 | 12 |
| Thử nghiệm cấu trúc 512 token | 92 | 13 |

Phương án chia theo heading giữ nhiều đoạn quá ngắn, gồm heading không có nội dung ngay sau nó. Đây là hạn chế thiết kế của bản thử nghiệm, không coi chunk ngắn hơn là tốt hơn. Bảng/câu dài có thể vượt budget để giữ nguyên nội dung.

Một số trường hợp cần đọc kết quả thay vì chỉ nhìn điểm:

- TC09: biến thể 400 token đưa nội dung triệu chứng/chẩn đoán lên đầu trong khi câu hỏi hỏi việc ngưng thuốc duy trì. Đây là ví dụ thứ hạng không phù hợp với ý định câu hỏi.
- TC32: biến thể 400 token có thể đưa phần “Thay đổi thuốc trong kế hoạch hành động hen” lên đầu, nhưng COVER dưới 0,5 vì gold trỏ vào đoạn khác. Đây là dấu hiệu nhãn chưa bao quát, chưa phải phán quyết về tính đầy đủ/an toàn của câu trả lời.
- TC50: biến thể mới truy xuất được đoạn về kháng sinh trong đợt cấp, một trường hợp cải thiện theo proxy. Các nhận xét là kiểm tra retrieval, không phải hướng dẫn điều trị.

## Quyết định sau thử nghiệm

- Giữ nguyên corpus production. Kết quả hiện tại chưa chứng minh cấu hình mới tốt hơn baseline.
- Ưu tiên kiểm tra/sửa trích xuất bảng và mất glyph, kèm đối chiếu ảnh nguồn và provenance; không dùng chunker để đoán lại chữ bị mất.
- Trước khi chọn cấu hình production, cần benchmark span độc lập được kiểm tra nguồn và rà soát mức đủ bằng chứng. Thử nghiệm này chưa xây xong bộ span đó và không tuyên bố thay thế nó.
- Nếu tiếp tục tối ưu chunking: xử lý heading liên tiếp, gom đoạn nhỏ trong cùng mục, giữ ngữ cảnh bảng và provenance nhiều trang, rồi đánh giá trên tập giữ lại chưa dùng để tinh chỉnh.

## Chạy lại từ thư mục gốc repository

```bash
venv/bin/python Data/chunking_eval/experiment_20261209/audit_extraction.py
HF_HUB_OFFLINE=1 venv/bin/python Data/chunking_eval/experiment_20261209/build_experiment.py
venv/bin/python Data/chunking_eval/experiment_20261209/evaluate.py
venv/bin/python Data/chunking_eval/experiment_20261209/verify_experiment.py
venv/bin/python Data/chunking_eval/experiment_20261209/make_report.py
```

Model cần có trong cache local; benchmark đã chạy trên NVIDIA GeForce RTX 3050 Ti Laptop GPU. Script tự chọn CPU nếu không thấy CUDA; latency CPU không so trực tiếp với bảng này. Model revisions, phiên bản thư viện, hash code và input nằm trong `comparison.json`; tokenizer revision nằm trong `manifest.json`. Chạy lại sẽ ghi đè artifact trong chính thư mục thử nghiệm này.

Không thay đổi production code, DB, golden datasets hay báo cáo lịch sử; không commit/push. Các file chunk mới là artifact dẫn xuất phục vụ thử nghiệm, không phải nhãn y khoa đã thẩm định.
