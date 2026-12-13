# Pipeline PDF → IR có đối chiếu nguồn

Pipeline thử nghiệm độc lập, chạy tài liệu mới mà không cần 192 chunk hoặc câu hỏi golden.
Mục tiêu là giữ bằng chứng đọc PDF và tăng khả năng tìm đúng tài liệu trong top 5.
Chưa thay thế retriever PostgreSQL của chatbot đang chạy.

## Luồng xử lý

PDF → Docling theo trang + PyMuPDF độc lập → đối chiếu nội dung → OCR trang nghi lỗi
→ giữ nội dung gốc và bổ sung phần đọc khác nhau, kèm cảnh báo
→ chunk theo trang/đoạn, giữ bảng → BGE-M3 parent + cửa sổ child
→ BM25 + dense parent/child → RRF → reranker → tổ hợp thứ hạng → top-k parent có trang trích dẫn.

- Không dùng golden để sửa chữ, chia chunk hay đưa đáp án vào danh sách ứng viên.
- OCR chỉ tự bổ sung một ký tự đầu có confidence ≥90 và hai từ kế tiếp khớp;
  không dùng OCR để thay số/liều trong text layer. PDF scan dùng OCR toàn trang và có cảnh báo riêng.
- Khi hai cách đọc bất đồng, giữ cả hai và báo cần đối chiếu. Điều này có thể tăng trùng lặp,
  không có nghĩa rằng mọi câu hoặc ô bảng đã được xác minh đúng.
- Chunk bảng lớn được giữ nguyên; child giúp tìm đoạn nhỏ, kết quả vẫn trả parent.
  Embedding/reranker giới hạn 1024 token nên parent dài có thể bị cắt khi chấm điểm.
- Lưu hash PDF, trang, cảnh báo, sửa OCR; artifact trang chứa cả Docling gốc và bằng chứng native.
- Không tự suy ra trang cấp cứu. Người nhập chỉ định dải trang như UI cũ.

## Cài đặt

Từ thư mục gốc dự án, dùng venv hiện có:

```bash
venv/bin/pip install -r requirements-ir.txt
```

Các dependency chính (Docling, sentence-transformers, rank-bm25…) nằm trong requirements
của dự án. Máy cần cache hai model `BAAI/bge-m3` và `BAAI/bge-reranker-v2-m3`;
CLI index/search dùng cache local, lưu revision vào manifest, không tự tải model mới.

OCR cần Tesseract với `vie` và `eng`. Trên Ubuntu 22.04 x86_64 có thể cài runtime
riêng vào venv, không cần sudo:

```bash
venv/bin/python -m pipeline.setup_ocr
```

Máy khác dùng Tesseract hệ thống. Có thể đặt `TESSERACT_CMD` tới executable;
nếu cần, đặt thêm `TESSDATA_PREFIX` và đường dẫn thư viện thích hợp.
Runtime venv không tự được đưa vào Docker. Docker cần cài dependency OCR/PyMuPDF tương ứng
trước khi bật extractor mới.

## Chạy tài liệu mới

Tạo JSON cấu hình, đường dẫn PDF tương đối tính từ gốc repository:

```json
{
  "documents": [{
    "pdf": "Data/tai_lieu_moi.pdf",
    "tag": "tai_lieu_moi",
    "name": "Tài liệu mới",
    "critical_pages": [10, 11],
    "warning_pages": [12]
  }]
}
```

Số trang là số trang vật lý PDF, bắt đầu từ 1. Đổi các dải trang theo tài liệu thực tế.
Dùng thư mục output mới/rỗng mỗi lần; pipeline từ chối ghi đè artifact đã có.

```bash
venv/bin/python -m pipeline.quality_ir --config documents.json --output Data/my_pdf_run --strategy verified_docling
venv/bin/python -m pipeline.ir_search index --chunks Data/my_pdf_run/chunks.json --output Data/my_ir_index
venv/bin/python -m pipeline.ir_search search --index Data/my_ir_index --config child50_blend --store ALL --query 'Dấu hiệu hen không được kiểm soát là gì?'
```

`--store ALL` tìm toàn corpus; để giống benchmark có router, truyền kho do QueryRouter trả về,
ví dụ `KHO_2_CHAM_SOC_HOI_PHUC_THEO_DOI`. CLI không tự gọi router.
`--strategy native` là nhánh đối chứng PyMuPDF, chưa được chọn vì điểm IR thấp hơn.
`--ocr off` bỏ OCR ở tài liệu có text, nhưng từ chối trang scan nhận diện được.
`--ocr audit` OCR tất cả trang, chậm hơn; không bảo đảm nhận diện đúng sơ đồ/hình.

Kết quả search gồm content parent, trang PDF, citation, thứ hạng, cảnh báo và điểm rerank.
Điểm rerank không phải xác suất đúng. Search kiểm tra hash của file index trước khi dùng.

## Nối vào UI upload hiện có

Adapter đã nối vào cùng `extract_chunks` mà upload đang gọi. Để chọn bằng cấu hình backend:

```bash
export KNOWLEDGE_PDF_EXTRACTOR=verified_docling
export KNOWLEDGE_PDF_OCR=auto
```

Khởi động lại backend với hai biến này để các upload mới dùng extractor mới.
Không đặt biến thì vẫn dùng Docling HybridChunker cũ. Chưa bật cấu hình này trong phiên chạy hiện tại.
Nhãn kho, embedding, ghi PostgreSQL và hiển thị phiên bản vẫn theo service cũ.
UI xem chunk có nhãn “Cần đối chiếu PDF” và chữ bổ sung theo OCR.
**Cập nhật 11/12/2026:** service không còn tự hiện; bản mới chờ quản trị viên duyệt (xem BAO_CAO_THUC_NGHIEM_E1_E8_20261211.md mục 7).

Phần parent/child IR và rank fusion hiện là module dùng chung cho CLI/benchmark;
chưa được nối vào `PgVectorRetriever`. Vì vậy chỉ bật extractor không tự mang điểm IR mới
vào chatbot. Không chạy ingest lại/ghi đè corpus cũ để triển khai thử nghiệm này.

## Artifact và kiểm tra

Kết quả cuối và giới hạn nằm trong `docs/BAO_CAO_PDF_IR_20261210.md`.
Artifact theo lần chạy ở `Data/ir_pipeline_eval/20261210/`:

- `final_pdf`: trích xuất trực tiếp PDF bằng phiên bản cuối.
- `final_eval`: từng câu, mọi cấu hình, split, model revision và input hash.
- `final_index`: index có thể tìm kiếm độc lập.
- Các thư mục `native1400_v2`, `verified`, `verified_eval`, `release_pdf`, `release_eval`
  là lịch sử thử nghiệm; không coi số đo của chúng là số đo phiên bản cuối.

```bash
PYTHONPATH=backend venv/bin/pytest backend/tests/modules/knowledge -q
venv/bin/python Data/ir_pipeline_eval/20261210/benchmark.py --final
```

Benchmark dùng 50 câu đã từng được xem: 30 development / 20 validation theo hash cố định,
không phải holdout độc lập. Chỉ chạy lại vào thư mục benchmark này khi có chủ đích cập nhật
kết quả: script benchmark có ghi đè kết quả cùng tên, khác với CLI build/index.

## Thử IR mới trên đúng 192 chunk cũ

`final_eval/old192_chunks.json` là bản chuẩn hóa schema, giữ nguyên ID và nội dung từng chunk cũ.
Có thể tạo index riêng để dùng cấu hình đạt Hit@5 92%, không cần đọc lại PDF hoặc thay vector DB:

```bash
venv/bin/python -m pipeline.ir_search index --chunks Data/ir_pipeline_eval/20261210/final_eval/old192_chunks.json --output Data/legacy_ir_index
venv/bin/python -m pipeline.ir_search search --index Data/legacy_ir_index --config child50_blend --store KHO_2_CHAM_SOC_HOI_PHUC_THEO_DOI --query 'Có cần súc miệng sau khi dùng thuốc hít không?'
```

Đây là tạo embedding/index thử nghiệm riêng; hai file embedding cũ không bị sửa.
Số 92% là trên benchmark có router; một truy vấn CLI với kho tự chọn không đại diện toàn bộ benchmark.

> Gói Git bàn giao đã lược bỏ artifact trung gian và dữ liệu sinh ra. Báo cáo này ghi nhận lần chạy lịch sử; các đường dẫn local và lệnh benchmark lịch sử có thể cần artifact ngoài nhánh. Xem [phạm vi gói bàn giao](../Data/ir_pipeline_eval/README_HANDOFF.md).
