# Báo cáo các bước xây dựng và đánh giá pipeline PDF → IR

Ngày thực hiện: 10/12/2026. Dự án: Aftercare-AI.

## 1. Mục tiêu và kết quả chính

Mục tiêu là kiểm tra nghi vấn Docling đọc PDF chưa tốt, xây pipeline tự động đến bước
Information Retrieval (IR), và so sánh với bộ 192 chunk cũ mà không làm mất dữ liệu cũ.

Đã xây pipeline chạy độc lập từ PDF đến index và truy vấn. Có bằng chứng Docling bỏ sót
một dòng bảng; pipeline mới giữ lại được dòng này. Tuy nhiên, chất lượng đọc tốt hơn ở
một số vị trí chưa dẫn đến cải thiện tất cả chỉ số IR.

| Phương án, có router | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---:|---:|---:|---:|---:|
| 192 chunk + baseline15 | 60% | 76% | 84% | 0,6847 | 88% |
| 192 chunk + child50_blend | 56% | 82% | 92% | 0,6963 | 98% |
| 203 chunk PDF mới + child50_blend | 46% | 82% | 88% | 0,6273 | 100% |

Đây là số đo của **bản cuối `final_eval`**, trên 50 câu đã từng được xem và dùng proxy
COVER ≥ 0,5. Chưa thể kết luận pipeline đọc mới tốt hơn bộ cũ toàn diện hoặc tổng quát
sang tài liệu mới. IR mới chưa thay thế retriever của chatbot đang chạy.

## 2. Bước 1 — Khảo sát pipeline cũ và giữ baseline

### Công việc

- Đọc tài liệu bàn giao chunking và lần theo luồng upload, đọc PDF, chunk, embedding,
  gán kho, lưu dữ liệu và retrieval hiện có.
- Phân biệt hai đường xử lý: bộ 192 chunk cũ dùng chunker theo trang; luồng upload
  hiện tại dùng Docling HybridChunker với giới hạn 400 token.
- Kiểm tra dữ liệu trang đã lưu và hai file embedding cũ.
- Dùng lại chunker legacy để tái tạo chunk từ dữ liệu trang đã lưu, so sánh toàn bộ record.

### Kết quả

- Tái tạo đúng toàn bộ 192 record cũ. Bộ cũ chia theo trang/đoạn, giữ nguyên trang chứa
  bảng; tên “semantic” không đồng nghĩa sử dụng embedding để tìm ranh giới chia đoạn.
- Dữ liệu trang cũ vẫn còn; script gốc tạo ra chính xác dữ liệu trang đó chưa được xác định.
- Không ingest lại DB, xóa hoặc ghi đè vector cũ trong thử nghiệm.
- Hai file sau giữ nguyên cùng SHA-256:
  - `Data/embedded_rag_chunks_bge_m3.json`
  - `Data/seeds/embedded_rag_chunks_bge_m3.json`

```text
738b9539e5f9cb86b5a26b0b28765528179f5c2f06425f122d3eb78eddc822ad
```

## 3. Bước 2 — Kiểm tra lỗi đọc trên PDF gốc

### Đầu vào

- PDF Bộ Y tế, Quyết định 1851/QĐ-BYT: 48 trang.
- PDF GINA 2023 bản dịch tiếng Việt: 51 trang; nhánh native lấy được nội dung ở 50 trang.
- Dữ liệu Docling đã lưu và dữ liệu trang cũ dùng làm đối chứng, không dùng text cũ để
  dựng corpus PDF mới.

### Thử nghiệm

Đối chiếu ảnh trang PDF, text layer, kết quả Docling, PyMuPDF và OCR tiếng Việt.
Trên trang bảng bị lỗi, thử ba cấu hình Docling:

| Cấu hình | Giữ được câu thứ tư trong bảng trang 15? |
|---|---|
| Backend mặc định, bật cell matching | Không |
| Tắt cell matching | Không |
| Đổi backend sang PDFium | Không |

### Phát hiện

**BYT trang PDF 15:** Docling mất câu “Giới hạn bất kỳ hoạt động nào do hen?”.
Log mặc định ghi 10/73 PDF cells không khớp hàng/cột nên bị loại khỏi bảng.
PyMuPDF đọc được câu này. Đây là lỗi trích xuất cấu trúc bảng, xảy ra trước chunking.

**BYT trang PDF 42:** lớp chữ thiếu ký tự X trong “Xác định”. Đổi reader text layer
không bảo đảm sửa được lỗi; OCR ảnh trang cung cấp bằng chứng cho chữ thiếu.
OCR cũng có thể đọc sai dấu hoặc số, nên không thay toàn bộ text layer bằng OCR.

Bằng chứng: docling_table_audit.json (`../Data/ir_pipeline_eval/20261210/docling_table_audit.json` — artifact local ngoài gói bàn giao).

## 4. Bước 3 — Xây bộ đọc native và OCR có ghi nhận bằng chứng

Triển khai tại `backend/src/modules/knowledge/ingest/quality_pdf.py`.

1. Đọc text, block, tọa độ và bảng bằng PyMuPDF.
2. Chuẩn hóa ký tự và khoảng trắng theo bộ cleaner hiện có.
3. Đối chiếu độ phủ từ giữa text layer và nội dung ghép từ block/bảng; nếu thiếu quá
   ngưỡng thì giữ text native làm fallback, đồng thời ghi cảnh báo.
4. Nhận diện trang nghi có lỗi lớp chữ hoặc trang scan để chạy Tesseract `vie+eng`.
5. Với trang có text, chỉ tự bổ sung một ký tự đầu của từ nếu OCR confidence ≥90,
   phần còn lại khớp chính xác và hai token kế tiếp khớp sau chuẩn hóa dấu để căn chỉnh.
6. Không dùng cơ chế bổ sung này để thay chữ số, đơn vị hoặc liều trong text layer.
7. Ghi trang PDF, hash nguồn, cảnh báo và chi tiết thay đổi. Trang scan dùng OCR toàn
   trang, được đánh dấu cần đối chiếu riêng.

OCR có ba chế độ: `off`, `auto`, `audit`. Runtime Tesseract tiếng Việt đã được chuẩn bị
trong venv của môi trường thử nghiệm; script `pipeline/setup_ocr.py` hỗ trợ Ubuntu 22.04
x86_64. Môi trường khác cần chuẩn bị Tesseract phù hợp.

Giới hạn: bộ dò lỗi không bao phủ mọi sơ đồ, ảnh trong trang có text hoặc PDF scan phức tạp.

## 5. Bước 4 — Thử cách chia chunk và đối chiếu hai bộ đọc

### Nhánh native thuần

Thử chunk native theo đoạn/câu, ngân sách 1400 ký tự, giữ bảng nguyên khối và có overlap
nhỏ. Tạo 177 chunk. Nhánh này khôi phục được lỗi đọc cụ thể nhưng Hit@5 có router chỉ
đạt 70% với cấu hình chọn trên development. Vì vậy không chọn native thuần làm phương án cuối.

### Nhánh kết hợp cuối

Triển khai tại `backend/src/modules/knowledge/ingest/verified_docling.py`:

1. Lấy Markdown từng trang từ Docling.
2. Đọc cùng trang độc lập bằng PyMuPDF/OCR.
3. Đối chiếu độ phủ từ; khi thiếu nội dung, bổ sung block native và ghi cảnh báo.
4. Giữ nguyên nội dung Docling khi hai reader bất đồng; không mặc định bảng native đúng hơn.
5. Giữ block ngắn và trang chỉ có ở một reader.
6. Bắt buộc giữ phần bổ sung có sửa OCR, kể cả khi độ phủ tổng thể đã cao.
7. Lưu cả Markdown Docling gốc và bằng chứng native trong artifact trang.
8. Dùng chunker theo trang với ngân sách 1200 ký tự, giữ bảng; tắt sửa từ bằng regex
   legacy trên nhánh mới và giữ trang ngắn.

Chunker được đưa vào `ingest/page_chunker.py`; `pipeline/chunker.py` giữ vai trò import
tương thích. Các giá trị mặc định legacy vẫn tái tạo đúng 192 record.

Bản cuối tạo **203 chunk**, gồm **188 chunk có cảnh báo**. Cảnh báo bao gồm khác biệt
bố cục/chuỗi chữ, không đồng nghĩa tất cả các chunk đó đều sai. Giữ cả hai bản đọc có thể
làm nội dung dài hoặc trùng lặp hơn, ảnh hưởng retrieval/rerank.

Word coverage chưa kiểm chứng đầy đủ vị trí ô bảng hay một khác biệt nhỏ trong bảng dài.
Tên chế độ `verified_docling` biểu thị có đối chiếu bổ sung, không phải chứng nhận nội dung đúng.

## 6. Bước 5 — Xây IR parent/child và các cấu hình đối chứng

Module dùng chung: `backend/src/modules/knowledge/ir_index.py`.
CLI: `pipeline/ir_search.py`.

```text
Chunk cha → BGE-M3 embedding cha ──────────────┐
          → cửa sổ con → embedding con ───────┤
          → BM25 ────────────────────────────┤
                                             ↓
Query → chọn kho → truy xuất → RRF → reranker → kết hợp thứ hạng → top-k chunk cha
```

- Child gồm cửa sổ 100 từ, overlap 25 từ; chỉ là đơn vị index, không thay nội dung parent.
- Dense parent, dense child và BM25 được hợp nhất bằng RRF; loại trùng theo parent.
- Reranker: `BAAI/bge-reranker-v2-m3`; embedding: `BAAI/bge-m3`.
- Cấu hình blend kết hợp thứ hạng retrieval và reranker với trọng số 0,5/0,5.
- Lọc kho trước truy xuất; kho không tồn tại trả kết quả rỗng.
- Embedding và reranker giới hạn 1024 token. Parent dài vẫn có thể bị cắt khi chấm điểm,
  dù nội dung parent trả về được giữ nguyên.
- CLI lưu revision model, hash index và kiểm tra hash khi tìm kiếm.

| Cấu hình | Số ứng viên / rerank tối đa | Child | Xếp hạng cuối |
|---|---:|---|---|
| `baseline15` | 15 / 15 | Không | Reranker |
| `wide50` | 50 / 50 | Không | Reranker |
| `wide50_blend` | 50 / 50 | Không | Retrieval + reranker |
| `wide50_rrf` | 50 / không chạy reranker | Không | RRF retrieval |
| `child50` | 50 / 50 | Có | Reranker |
| `child50_blend` | 50 / 50 | Có | Retrieval + reranker |

## 7. Bước 6 — Thiết lập phép đo IR

- Dùng `Data/golden_dataset_v2.json`: 50 câu. Không nhầm với file `golden_dataset.json`
  đang mở trong IDE.
- Chia 30 development / 20 validation theo hash cố định của ID câu hỏi.
- Thử sáu cấu hình trên cả chế độ có QueryRouter và tìm toàn kho.
- Chọn cấu hình theo development: ưu tiên Hit@5, rồi MRR@5, rồi Hit@1.
- Tính relevance proxy bằng COVER ≥0,5:

```text
COVER = số bigram chung giữa candidate và nội dung gold / số bigram của candidate
```

- Với bộ 192 chunk, đo thêm đúng ID golden; kết quả các chỉ số tương ứng trùng proxy
  trong lần chạy này.
- Không nhét gold vào candidate pool, không dùng LLM tự tạo nhãn để coi là ground truth.
- Ghi mọi cấu hình, kết quả từng câu, revision model và hash đầu vào.

| Chỉ số | Ý nghĩa |
|---|---|
| Hit@1, Hit@3, Hit@5 | Tỷ lệ câu có ít nhất một chunk liên quan trong top k |
| MRR@5 | Trung bình nghịch đảo thứ hạng kết quả liên quan đầu tiên trong top 5; không có thì bằng 0 |
| Candidate hit | Tỷ lệ câu có ít nhất một chunk liên quan trong pool trước xếp hạng cuối |

Candidate hit không phải Recall toàn bộ tài liệu. Precision@k, Recall@k đầy đủ, MAP,
nDCG và latency production chưa được đo trong lượt thử này.

**Giới hạn:** 50 câu đã từng được xem, validation không phải holdout độc lập. Nhãn proxy
suy từ chunk cũ có thiên lệch theo cách chunking. Benchmark chia sẻ pool điểm reranker
để tiết kiệm tính toán, không dùng thời gian của pool để kết luận latency production.

## 8. Bước 7 — Rà soát, sửa lỗi và chạy lại

Rà soát độc lập phát hiện và đã sửa:

| Vấn đề phát hiện | Cách sửa |
|---|---|
| Thay toàn bộ bảng Docling bằng native có thể xóa hàng hợp lệ | Giữ cả hai khi có khác biệt, đánh dấu đối chiếu |
| Đoạn ngắn/native-only page bị bỏ sót | Giữ block ngắn và hợp các trang của hai reader |
| Regex legacy sửa từ mà không có bằng chứng OCR | Tắt sửa lexical legacy trên nhánh mới |
| Thay đổi OCR không đi tới chunk cuối khi coverage cao | Bắt buộc giữ block bổ sung có thay đổi OCR |
| API response model bỏ mất metadata mới | Thêm trường pdf_pages, quality_warnings, ocr_corrections |
| UI không thể hiện cảnh báo đọc tài liệu | Hiện nhãn cần đối chiếu và chữ bổ sung theo OCR |
| Embedding trả thiếu bị zip cắt im lặng | Kiểm tra số vector, 1024 chiều và giá trị finite trước ingest |

Kết quả kiểm chứng của phiên triển khai:

- 26 kiểm thử knowledge đạt, gồm PDF thật, tái tạo 192 record, các biên merge/OCR,
  lọc kho, embedding và HTTP response.
- Frontend production build đạt.
- CLI build chạy trực tiếp từ hai PDF gốc.
- CLI index tạo 203 parent và 661 child.
- CLI search câu “Giới hạn bất kỳ hoạt động nào do hen?” trả BYT trang 15 ở hạng 1.
  Đây là smoke test cho lỗi đọc đã biết, không phải một câu bổ sung vào benchmark.

## 9. Kết quả đầy đủ của bản cuối

Các bảng dưới được chép trực tiếp từ `final_eval/comparison.json`; đều là toàn bộ 50 câu,
COVER ≥0,5. Không chọn cấu hình dựa trên cột kết quả toàn bộ 50 câu.

### 192 chunk cũ — có router

| Cấu hình | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---:|---:|---:|---:|---:|
| `baseline15` | 60% | 76% | 84% | 0.6847 | 88% |
| `wide50` | 62% | 78% | 82% | 0.6913 | 96% |
| `wide50_blend` | 54% | 76% | 90% | 0.6730 | 96% |
| `wide50_rrf` | 52% | 72% | 82% | 0.6187 | 96% |
| `child50` | 60% | 78% | 82% | 0.6813 | 98% |
| `child50_blend` | 56% | 82% | 92% | 0.6963 | 98% |

### 192 chunk cũ — tìm toàn kho

| Cấu hình | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---:|---:|---:|---:|---:|
| `baseline15` | 56% | 74% | 80% | 0.6507 | 86% |
| `wide50` | 58% | 76% | 78% | 0.6573 | 96% |
| `wide50_blend` | 50% | 74% | 88% | 0.6387 | 96% |
| `wide50_rrf` | 44% | 70% | 80% | 0.5697 | 96% |
| `child50` | 56% | 76% | 78% | 0.6440 | 98% |
| `child50_blend` | 52% | 78% | 88% | 0.6563 | 98% |

### 203 chunk đọc lại PDF — có router

| Cấu hình | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---:|---:|---:|---:|---:|
| `baseline15` | 44% | 76% | 84% | 0.6070 | 92% |
| `wide50` | 44% | 72% | 84% | 0.5903 | 100% |
| `wide50_blend` | 42% | 78% | 86% | 0.6023 | 100% |
| `wide50_rrf` | 48% | 70% | 82% | 0.5970 | 100% |
| `child50` | 44% | 72% | 82% | 0.5830 | 100% |
| `child50_blend` | 46% | 82% | 88% | 0.6273 | 100% |

### 203 chunk đọc lại PDF — tìm toàn kho

| Cấu hình | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---:|---:|---:|---:|---:|
| `baseline15` | 44% | 74% | 84% | 0.6020 | 90% |
| `wide50` | 44% | 70% | 82% | 0.5813 | 100% |
| `wide50_blend` | 42% | 78% | 86% | 0.5990 | 100% |
| `wide50_rrf` | 46% | 70% | 82% | 0.5870 | 100% |
| `child50` | 44% | 70% | 82% | 0.5770 | 100% |
| `child50_blend` | 46% | 78% | 86% | 0.6190 | 100% |

### Development / validation của cấu hình chọn khi có router

| Corpus | Tập | Số câu | Cấu hình | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---|---:|---|---:|---:|---:|---:|---:|
| 192 chunk | development | 30 | `child50_blend` | 53.33% | 73.33% | 86.67% | 0.6539 | 96.67% |
| 192 chunk | validation | 20 | `child50_blend` | 60.00% | 95.00% | 100.00% | 0.7600 | 100.00% |
| 203 chunk | development | 30 | `child50_blend` | 46.67% | 70.00% | 80.00% | 0.5956 | 100.00% |
| 203 chunk | validation | 20 | `child50_blend` | 45.00% | 100.00% | 100.00% | 0.6750 | 100.00% |

### Diễn giải kết quả

- Giữ 192 chunk, đổi IR: Hit@5 tăng 8 điểm phần trăm, MRR tăng khoảng 0,0117,
  nhưng Hit@1 giảm 4 điểm phần trăm. Có 4 câu cải thiện top 5, không có câu mất top 5.
- Đọc lại PDF thành 203 chunk, đổi IR: Hit@5 tăng 4 điểm phần trăm so baseline,
  nhưng Hit@1 giảm 14 điểm phần trăm và MRR giảm khoảng 0,0573.
  Có 4 câu cải thiện top 5 và 2 câu mất top 5.
- Bộ 203 chunk có candidate hit 100% nhưng Hit@5 chỉ 88%: ở 6 câu, pool có chunk được
  proxy coi là liên quan nhưng xếp hạng cuối không đưa nó vào top 5. Đây là bằng chứng
  cần tiếp tục kiểm tra ranking và biểu diễn chunk, không chỉ reader PDF.
- Với bộ mới, bootstrap mô tả cho chênh lệch Hit@5 là [-6, +14] điểm phần trăm;
  chưa đủ cơ sở kết luận mức tăng tổng quát. Chi tiết độ nhạy COVER ở báo cáo kết quả.

## 10. Bước 8 — Nối vào upload và xác định phạm vi triển khai

Adapter ở `ingest/extract.py` hỗ trợ ba chế độ:

- `docling`: mặc định cũ.
- `quality_native`: nhánh đối chứng native.
- `verified_docling`: Docling kết hợp đối chiếu native/OCR.

Bật chế độ mới cho các upload tiếp theo bằng cấu hình backend:

```bash
export KNOWLEDGE_PDF_EXTRACTOR=verified_docling
export KNOWLEDGE_PDF_OCR=auto
```

Cần khởi động lại backend với cấu hình này và đủ dependency. Phiên thử nghiệm chưa đổi
mặc định đang chạy. Nhãn kho vẫn dựa trên dải trang quản trị viên nhập.

**Phần IR parent/child và rank fusion mới hiện dùng ở CLI/benchmark, chưa nối vào
PgVectorRetriever.** Chỉ bật extractor không tự áp dụng điểm IR mới vào chatbot.
Service upload hiện tự hiện phiên bản sau ingest; cảnh báo không tạo bước duyệt bắt buộc.

## 11. Cách chạy lại pipeline

Từ gốc repository, dùng các tên output mới/rỗng để tránh ghi đè:

```bash
# 1. PDF → dữ liệu trang và chunk
venv/bin/python -m pipeline.quality_ir \
  --config Data/ir_pipeline_eval/20261210/documents.json \
  --output Data/my_pdf_run \
  --strategy verified_docling

# 2. Chunk → index parent/child
venv/bin/python -m pipeline.ir_search index \
  --chunks Data/my_pdf_run/chunks.json \
  --output Data/my_ir_index

# 3. Truy vấn độc lập
venv/bin/python -m pipeline.ir_search search \
  --index Data/my_ir_index \
  --config child50_blend \
  --store ALL \
  --query 'Giới hạn bất kỳ hoạt động nào do hen?'
```

CLI không tự gọi router; `--store ALL` tìm toàn corpus. Muốn giống chế độ có router,
truyền kho do QueryRouter trả về. File cấu hình ví dụ gồm hai PDF và nhãn trang đã dùng;
tài liệu mới cần thay đường dẫn, tên và dải trang tương ứng.

Kiểm thử code:

```bash
PYTHONPATH=backend venv/bin/pytest backend/tests/modules/knowledge -q
cd frontend
npm run build
```

Chạy lại benchmark, có chủ đích cập nhật kết quả:

```bash
venv/bin/python Data/ir_pipeline_eval/20261210/benchmark.py --final
venv/bin/python Data/ir_pipeline_eval/20261210/summarize_final.py
```

Khác CLI build/index, script benchmark ghi đè output cùng tên trong `final_eval`.
Các yêu cầu môi trường, OCR và cache model xem [hướng dẫn pipeline](PIPELINE_PDF_IR.md).

## 12. File triển khai và artifact cần xem

| File / thư mục | Vai trò |
|---|---|
| `backend/src/modules/knowledge/ingest/quality_pdf.py` | Native extraction, kiểm tra coverage, OCR có điều kiện |
| `backend/src/modules/knowledge/ingest/verified_docling.py` | Hợp bằng chứng Docling/native theo trang |
| `backend/src/modules/knowledge/ingest/page_chunker.py` | Chunker dùng chung, giữ default legacy |
| `backend/src/modules/knowledge/ir_index.py` | Parent/child, BM25, RRF và rank fusion |
| `pipeline/quality_ir.py` | CLI tạo artifact PDF → chunk |
| `pipeline/ir_search.py` | CLI tạo index và truy vấn |
| `Data/ir_pipeline_eval/20261210/final_pdf/` | Trang/chunk bản cuối, hash nguồn, môi trường |
| `Data/ir_pipeline_eval/20261210/final_index/` | Index 203 parent/661 child, manifest và smoke search |
| `Data/ir_pipeline_eval/20261210/final_eval/comparison.json` | Toàn bộ cấu hình và các tập đánh giá |
| `Data/ir_pipeline_eval/20261210/final_eval/per_query.json` | Kết quả từng câu |
| `Data/ir_pipeline_eval/20261210/final_eval/summary.json` | Độ nhạy COVER và bootstrap mô tả |
| `Data/ir_pipeline_eval/20261210/final_eval/benchmark_manifest.json` | Model revision, GPU, package version và hash |

`release_pdf`/`release_eval` là lần chạy trước bản cuối, dù cũng có 203 chunk.
`verified`/`verified_eval` là nhánh thử trước đó với 188 chunk.
Không lấy điểm của các nhánh này để gán cho bản cuối `final_pdf`.

## 13. Những việc còn lại

1. Xây bộ câu hỏi chưa từng dùng để chọn cấu hình, gán nhãn liên quan theo trang/đoạn
   độc lập với chunk cũ; kiểm tra lại bằng người hiểu tài liệu.
2. Phân tích những câu có ứng viên đúng nhưng bị xếp thấp; kiểm tra trùng lặp, parent quá
   dài, truncation và thông tin bảng trước khi thay thuật toán hoặc tăng thêm tham số.
3. Đánh giá thêm sai vị trí ô, số liệu, sơ đồ và trang scan; không chỉ đo word coverage.
4. Đo latency, tài nguyên và các chỉ số IR bổ sung trước khi đưa vào luồng chatbot.
5. Chỉ cân nhắc thay corpus/retriever mặc định khi có bằng chứng phù hợp với tiêu chí
   chất lượng; hiện bộ 192 vẫn là baseline được giữ nguyên.

## 14. Tài liệu liên quan

- [Báo cáo kết quả PDF → IR](BAO_CAO_PDF_IR_20261210.md).
- [Hướng dẫn chạy pipeline](PIPELINE_PDF_IR.md).
- Kế hoạch thực hiện (`plans/2026-12-10-pdf-ir-pipeline.md` — artifact local ngoài gói bàn giao).
- [Kết quả benchmark cuối](../Data/ir_pipeline_eval/20261210/final_eval/comparison.json).

Báo cáo mô tả công việc và số đo của phiên triển khai; việc tạo tài liệu này không chạy lại
model, không đổi code pipeline và không thay đổi database/vector đang dùng.

> Gói Git bàn giao đã lược bỏ artifact trung gian và dữ liệu sinh ra. Báo cáo này ghi nhận lần chạy lịch sử; các đường dẫn local và lệnh benchmark lịch sử có thể cần artifact ngoài nhánh. Xem [phạm vi gói bàn giao](../Data/ir_pipeline_eval/README_HANDOFF.md).
