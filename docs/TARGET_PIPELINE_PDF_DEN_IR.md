# Bàn giao: pipeline mục tiêu từ upload PDF đến IR

Ngày chốt: **10/12/2026**.

Gói Git đã được rút gọn: chỉ giữ code/test cần thiết, tài liệu và kết quả tổng hợp cuối. Các đường dẫn đến chunk/vector, script benchmark lịch sử và trace trong tài liệu là tham chiếu artifact local, không mặc định có trong nhánh này. Xem [phạm vi gói bàn giao](../Data/ir_pipeline_eval/README_HANDOFF.md).

## 1. Mục tiêu bàn giao và quyền lựa chọn giải pháp

Xây pipeline để người quản trị tải PDF lên, hệ thống đọc và chia đoạn, đề xuất kho, cho xem trước/sửa/duyệt, sau đó đưa tài liệu vào tìm kiếm RAG. Điểm kết thúc là **top 5 đoạn liên quan có nguồn trích dẫn**, chưa sinh câu trả lời bằng LLM.

**Tính chất tài liệu:** Những cách làm đã triển khai/thử nghiệm trong phiên làm việc này chỉ là **đề xuất để tham khảo**, không phải kiến trúc đã chốt hay giải pháp bắt buộc phải kế thừa. Bao gồm extractor `verified_docling`, bộ 203 chunk, parent/child, fusion/blend, router gán nhãn và ALL dùng chung hai kho. Người nhận được giữ, sửa hoặc thay bằng cách khác nếu có số liệu chứng minh chất lượng và tốc độ phù hợp.

Các kết quả đã đo là bằng chứng đối chiếu, không phải bằng chứng rằng phương án được đề xuất là tốt nhất. Thứ tự triển khai, cấu hình và ngưỡng nghiệm thu đề xuất trong tài liệu cũng có thể được điều chỉnh với lý do và phép so sánh rõ ràng.

Mục tiêu và các ràng buộc cần giữ:

- Tự động hóa nhập tài liệu; vẫn có **xem trước và duyệt**.
- **Người nhận tự nghiên cứu và chọn cách chunking, số lượng/kích thước chunk, cách tổ chức kho và định tuyến tìm kiếm.** Không bắt buộc semantic chunking, parent/child, chia theo trang hay thiết kế ALL dùng chung hai kho.
- Nghiệm thu theo chất lượng IR, độ trễ và tính đúng của luồng upload/duyệt; cần giải thích thiết kế và chứng minh bằng phép đo, không cần làm giống phương án thử trước.
- Ưu tiên tốc độ: **không dùng rerank 50 làm cấu hình mục tiêu**. So chất lượng ở cùng ngân sách baseline15 trước.
- Bảo toàn bộ 192 chunk/vector cũ. Bộ đọc PDF mới phải chứng minh lợi ích; không mặc định 203 chunk tốt hơn.
- Có báo cáo IR và độ trễ trước khi thay cấu hình đang phục vụ.

**203 là số chunk của một lần thử, không phải số chunk mục tiêu.** Không ép tài liệu mới thành 192 hay 203 đoạn. Những ngưỡng nghiệm thu và thứ tự triển khai dưới đây là đề xuất kỹ thuật cho người nhận việc; không phải kết quả đã đạt.

## 2. Hiện trạng phải nắm trước khi làm

| Hạng mục | Hiện trạng |
|---|---|
| Upload web | Đọc PDF → chunk → embedding → lưu DB; xử lý xong ở trạng thái chờ duyệt (đã làm 11/12/2026, trước đó tự hiện) |
| Gán nhãn upload | Admin nhập dải trang cấp cứu/cảnh báo; trang không nhập mặc định Kho 2 |
| Extractor mặc định | Docling HybridChunker |
| Extractor thử nghiệm | `verified_docling`: Docling + native text + OCR có kiểm soát, bật opt-in |
| IR production | `PgVectorRetriever`: router → dense/BM25 → RRF → reranker |
| IR parent/child mới | Đã có module/CLI/benchmark, chưa tích hợp vào retriever chatbot |
| ALL ở production | Router query có ALL để tìm toàn bộ; bộ lọc kho cụ thể chưa hỗ trợ chunk ALL như thành viên chung |
| Tự gán kho bằng router | Chỉ mới đo offline; kết quả giảm, chưa triển khai |

Không coi “bật extractor mới” là đã bật IR mới. Không coi nút “Xem đoạn” hiện tại là cổng duyệt: (tình trạng 10/12; từ 11/12 đã có cổng duyệt riêng).

## 3. Baseline bắt buộc dùng để đối chiếu

Cùng 50 câu `Data/golden_dataset_v2.json`, router câu hỏi hiện có, nhãn kho cũ, cấu hình `baseline15`: mỗi nhánh dense/BM25 lấy tối đa 15 ứng viên, hợp nhất rồi rerank tối đa 15, đánh giá top 5.

| Chỉ số | Bộ 192 cũ | Bộ 203 đọc lại PDF |
|---|---:|---:|
| Hit@1 | **60% (30/50)** | 44% (22/50) |
| Hit@3 | 76% (38/50) | 76% (38/50) |
| Hit@5 | 84% (42/50) | 84% (42/50) |
| MRR@5 | **0,68467** | 0,60700 |
| Candidate hit | 88% (44/50) | **92% (46/50)** |

Candidate hit chỉ là có ít nhất một đáp án trong pool trước rerank, không phải recall đầy đủ.

Thử gán lại kho bằng router, ALL thuộc cả hai kho, ở **baseline15**:

| Corpus | Hit@5 nhãn cũ | Hit@5 nhãn tự động | MRR@5 cũ → tự động |
|---|---:|---:|---:|
| 192 | 84% | 78% | 0,68467 → 0,63400 |
| 203 | 84% | 82% | 0,60700 → 0,60367 |

Ví dụ lỗi cần giữ làm regression: TC09, chunk `CHK-BYT_1851-P21-03` về thuốc duy trì bị chuyển từ Kho 2 sang Kho 1 chỉ vì chứa “đợt cấp”; query tìm Kho 2 không còn thấy đoạn đó.

**Giới hạn:** 50 câu đã từng được xem; split 30 development / 20 validation không phải holdout độc lập. Relevance mới dựa trên proxy COVER ≥ 0,5 so với gold của chunk cũ, có thiên lệch theo cách chia đoạn. Không dùng điểm này để khẳng định an toàn lâm sàng hoặc khả năng tổng quát hóa. Chưa có phép đo latency production đối chiếu đủ điều kiện.

## 4. Luồng mục tiêu

```text
PDF + khóa tài liệu + nhãn phiên bản + tên trích dẫn
  → lưu bản nguồn, hash và phiên bản nháp
  → trích xuất theo trang, kiểm tra chất lượng đọc
  → tạo các đơn vị truy xuất theo phương pháp người nhận lựa chọn
  → tổ chức chỉ mục/kho theo thiết kế được đánh giá, lưu căn cứ nếu có phân loại
  → xem trước PDF và chunk, sửa nội dung/nhãn nếu cần
  → tạo hoặc cập nhật embedding/index trong vùng staging
  → kiểm tra index đầy đủ, người quản trị duyệt
  → kích hoạt phiên bản mới; phiên bản cũ ngừng phục vụ

Query bệnh nhân
  → định tuyến/lọc theo thiết kế đã chọn
  → truy xuất và hợp nhất kết quả, chỉ lấy phiên bản đã duyệt
  → khử trùng kết quả
  → rerank tối đa 15 đoạn
  → top 5 đoạn + citation + trang nguồn
```

Có thể embedding sớm để giảm thời gian chờ duyệt, nhưng chunk chưa duyệt tuyệt đối không được trả về khi tìm kiếm. Nếu sửa nội dung sau embedding, phải tạo lại vector và cập nhật BM25 trước khi kích hoạt.

## 5. Đề xuất kỹ thuật theo từng bước

### 5.1 Đọc PDF

- Dùng PDF gốc làm nguồn; lưu SHA-256, phiên bản, số trang vật lý PDF bắt đầu từ 1.
- Có thể tham khảo extractor `verified_docling` hiện có; không bắt buộc sử dụng. Người nhận tự chọn cách đọc PDF và chứng minh chất lượng trích xuất bằng đối chiếu nguồn.
- Đối chiếu Docling/native text; dùng OCR khi cần. Không đoán hoặc tự sửa số/liều khi nguồn bất đồng.
- Giữ heading, bảng, trang nguồn và audit. Đánh dấu thiếu chữ/bất đồng để người duyệt xem.
- Có bằng chứng kiểm tra trên PDF thật: BYT trang 15 bị Docling bỏ câu; trang 42 có lỗi lớp chữ ở “Xác định”.
- Không coi word coverage cao là chứng minh bảng đúng hàng/cột. Không nối hai bản đọc gần trùng thành đoạn dài một cách vô điều kiện.

### 5.2 Chunking — người nhận tự thiết kế

- Tự lựa chọn thuật toán, kích thước, overlap, cách xử lý bảng, cách dùng heading và có/không dùng parent/child. Không chốt trước số chunk hay thuật toán; lựa chọn bằng kết quả IR và độ trễ.
- Các yêu cầu dưới đây là tính toàn vẹn nguồn và khả năng kiểm tra, không áp đặt cách chia đoạn.
- Không tách điều kiện, phủ định, đơn vị, liều hoặc tiêu đề cột khỏi phần chúng chi phối.
- Chunk nhiều trang phải giữ đầy đủ danh sách trang nguồn; không chỉ gắn trang đầu rồi làm mất provenance.
- Đo phân bố token, số đoạn trùng, số chunk vượt giới hạn model. Không chỉ đặt ngưỡng theo ký tự.
- Parent dài vượt 1024 token có nguy cơ bị cắt khi embedding/rerank trong cấu hình hiện có. Phải báo số lượng và thử cách xử lý; không mặc định tăng giới hạn token sẽ đủ nhanh.
- Parent/child là tùy chọn thử nghiệm. Nếu dùng child, map về parent rõ ràng; top 5 không được trả lặp cùng parent. Tránh kết quả trùng lặp làm giảm số nội dung hữu ích trong top 5.

### 5.3 Tổ chức kho và định tuyến — người nhận tự thiết kế

- Tự quyết định giữ hai kho, dùng kho chung, đa nhãn hay phương án khác. Không bắt buộc gán nhãn bằng QueryRouter hiện có, không bắt buộc lưu nhãn ALL hoặc áp dụng ALL thuộc cả hai kho.
- Phương án ALL đã thử và chỉ số giảm ở mục 3 là bằng chứng tham khảo, không phải thiết kế phải triển khai. Cần tách ảnh hưởng của phân loại nội dung với ảnh hưởng của bộ lọc khi đánh giá.
- Nếu có đề xuất nhãn/phân kho, lưu căn cứ, phiên bản phương pháp và lịch sử chỉnh sửa để xem trước/duyệt. Cách lưu và schema do người nhận quyết định.
- Nếu thay cấu trúc kho, phải xử lý tương thích router, API, bộ lọc và index hiện có; chứng minh các nhánh tìm kiếm trả đúng phạm vi, không bỏ sót vì nhãn sai và không lặp nội dung.
- `safety_tier` và phân luồng triệu chứng bệnh nhân là khái niệm khác với cách tổ chức kho IR. Không tự thay mức nguy cơ khi đổi kho; kiểm tra các consumer và nêu rõ cách tương thích.
- Thử nghiệm trên bản sao, không sửa nhãn corpus 192 đang phục vụ.

### 5.4 Xem trước, duyệt và phiên bản

- UI hiển thị nội dung truy xuất, trang nguồn và cảnh báo extraction để sửa/duyệt. Nếu thiết kế có nhãn/kho, hiển thị đề xuất, căn cứ và cho chỉnh theo mô hình đã chọn.
- Hai trường nhập trang cấp cứu/cảnh báo cũ không còn là thao tác bắt buộc. Có thể giữ trong phần nâng cao để ghi đè có truy vết.
- Upload/xử lý xong ở trạng thái chờ duyệt, không tự hiện. Khai thác trạng thái nháp hiện có nếu đáp ứng được, tránh thêm migration không cần thiết.
- Chỉ người có quyền duyệt mới kích hoạt. Chuẩn bị index hoàn chỉnh trước khi chuyển phiên bản.
- Bản cũ vẫn phục vụ trong lúc xử lý/duyệt bản mới. Nếu bản mới lỗi thì không làm ẩn hoặc xóa bản cũ.
- Khi duyệt, đảm bảo dense/BM25 nhất quán về phiên bản; refresh cache đúng lúc, không trộn phiên bản cũ và mới. Có thao tác quay lại bản cũ.

### 5.5 IR và giới hạn tốc độ

Cấu hình xuất phát: `candidate_k=15` mỗi nhánh, `rerank_k=15`, `top_k=5`. Model hiện có BGE-M3 và bge-reranker-v2-m3; đóng băng revision/token limit khi so sánh.

- Các nhánh truy xuất phải thống nhất phạm vi dữ liệu theo thiết kế kho đã chọn, không trả nội dung trùng lặp.
- Lọc quyền/trạng thái tài liệu trước khi lấy ứng viên, không chờ tới sau top-k mới loại tài liệu chưa duyệt.
- Rerank tối đa 15 cặp query–chunk, không lén tăng lên 50 để đạt điểm.
- Thử ngân sách rerank 5/10/15 nếu cần tối ưu. Mỗi cấu hình phải công bố candidate budget, rerank budget, số token và quality/latency.
- Parent/child, fusion/blend là lựa chọn cần ablation, không mặc định cấu hình từng đạt tốt với rerank50 sẽ tốt ở rerank15.
- Query embedding, model và index cần được tái sử dụng trong service; không load model mỗi request như CLI thử nghiệm.
- Output IR: `chunk_id`, nội dung, citation/tên tài liệu, trang nguồn, phiên bản, kho, thứ hạng và score. Score reranker không phải xác suất đúng.

## 6. Lộ trình đề xuất và phép đo đối chiếu

### Giai đoạn A — tái lập mốc

1. Kiểm tra trạng thái repo, môi trường, model revision và hash corpus/vector; bảo toàn mọi thay đổi đang có.
2. Tái lập 192 và 203 với baseline15 trong cùng harness.
3. Đo latency baseline trên máy dự định phục vụ; ghi CPU/GPU, threads, batch size, token limit, phiên bản thư viện, trạng thái cache.

### Giai đoạn B — thử nghiệm cô lập

Tái lập đối chứng bắt buộc; các nhánh thử dưới đây là khung gợi ý. Người nhận điều chỉnh theo thiết kế, nhưng phải tách được tác động của chunking, tổ chức kho và retrieval:

| Nhánh | Nội dung/chunk | Nhãn | IR |
|---|---|---|---|
| Đối chứng | 192 cũ | Cũ | baseline15 |
| Mốc đọc lại | 203 đã có | Cũ | baseline15 |
| Cải thiện extraction/chunking | Corpus thử mới | Cố định/đã duyệt | baseline15 |
| Tổ chức kho/định tuyến | Cùng corpus đối chứng | Phương án người nhận lựa chọn | baseline15 |
| Nhãn sau duyệt | Cùng corpus thử | Được rà soát | baseline15 |
| Tối ưu tốc độ | Corpus/nhãn cố định | Cố định | rerank 5/10/15 |

Không dùng gold để sửa nội dung, chèn đáp án vào pool, tạo câu hỏi phục vụ riêng đoạn mới hoặc tự sinh expected rồi gọi là ground truth.

### Giai đoạn C — tích hợp khi có bằng chứng

- Nối extraction/chunking/label suggestion vào upload staging.
- Thực hiện xem trước/duyệt và vòng đời phiên bản.
- Tích hợp thiết kế kho/định tuyến đã chọn đồng bộ vào các nhánh retrieval và offline index; nếu chọn ALL dùng chung thì kiểm thử đúng semantics đó.
- Test web với PDF ngắn; chứng minh trước duyệt không tìm thấy, sau duyệt tìm được, sửa nội dung làm mới index, rollback giữ bản cũ.
- Chỉ thay corpus/config phục vụ khi đáp ứng tiêu chí đã thống nhất. Nếu chưa đạt, giữ baseline và báo rõ phần chưa đạt.

## 7. Tiêu chí nghiệm thu đề xuất

### Chất lượng IR

- Báo Hit@1/3/5, MRR@5, candidate hit, kết quả từng câu và cặp tăng/giảm.
- Mốc tối thiểu trên 50 câu cũ: Hit@1 ≥ 60%, Hit@3 ≥ 76%, Hit@5 ≥ 84%, MRR@5 ≥ 0,68467 ở rerank ≤ 15. Đây là mục tiêu đề xuất, không phải lời hứa thuật toán sẽ đạt.
- Để gọi “tốt hơn”: phải chỉ rõ chỉ số cải thiện cùng ngân sách, không che giảm ở chỉ số khác. Báo các ca regression và sai số; không kết luận chỉ dựa vào vài điểm phần trăm trên mẫu nhỏ.
- Bổ sung tập câu hỏi mới và relevance theo nội dung/trang được rà soát độc lập cho corpus mới; tách development/test trước khi tối ưu. Chưa có tập này thì chỉ được kết luận cải thiện trên benchmark cũ.
- Chỉ báo Recall/Precision/MAP/nDCG đúng nghĩa khi có relevance labels đủ phù hợp; không đổi tên Hit@5 thành Recall@5.

### Độ trễ

- Đo riêng query embedding, retrieval dense/BM25, fusion, rerank và tổng IR.
- Warm model, cùng phần cứng và workload; chạy lặp tối thiểu 3 lượt bộ 50 câu, xen kẽ thứ tự cấu hình để giảm thiên lệch cache; báo p50/p95 và số mẫu. Cold start báo riêng.
- Phép đo tốc độ phải thực sự chạy reranker; không dùng cache điểm từ benchmark rồi gọi đó là latency.
- Mục tiêu đề xuất: tổng IR p95 không vượt baseline15 đo cùng điều kiện. Chưa có SLA mili-giây được chốt; không tự công bố đạt SLA khi chưa đo.

### Tính đúng chức năng

- Tìm kiếm đúng phạm vi theo thiết kế kho đã chọn, không mất đáp án do bộ lọc không nhất quán và không trùng kết quả; không bắt buộc semantics ALL.
- Tài liệu/chunk chưa duyệt không lọt vào dense hoặc BM25.
- Phiên bản cũ còn dùng khi bản mới chưa duyệt/lỗi; chuyển phiên bản và rollback nhất quán.
- Giữ bằng chứng trang/heading/bảng, không làm mất điều kiện và phủ định.
- Bộ 192/vector gốc không bị ghi đè; các artifact thử nghiệm ghi thư mục riêng, có manifest/hash.

## 8. File cần đọc và điểm thay đổi dự kiến

| Vùng | File |
|---|---|
| UI upload/preview | `frontend/src/components/Auth/AdminKnowledge.jsx` |
| API/service phiên bản | `backend/src/modules/knowledge/router.py`, `service.py`, `repository.py`, `models.py` |
| Extraction/chunking | `backend/src/modules/knowledge/ingest/extract.py`, `pipeline.py`, `quality_pdf.py`, `verified_docling.py`, `page_chunker.py` |
| Nhãn upload | `backend/src/modules/knowledge/ingest/labeler.py` |
| Query router | `backend/src/modules/knowledge/query_router.py` |
| IR đang chạy | `backend/src/modules/knowledge/retriever.py`, `pgvector_store.py`, `bm25.py`, `reranker.py` |
| IR offline | `backend/src/modules/knowledge/ir_index.py`, `pipeline/ir_search.py` |
| Build PDF offline | `pipeline/quality_ir.py` |
| Benchmark trước | `Data/ir_pipeline_eval/20261210/benchmark.py`, `final_eval/`, `final_pdf/`, `final_index/` |
| Thử ALL | `Data/ir_pipeline_eval/20261210/all_shared/evaluate.py`, `results.json`, `labels.json`, `manifest.json` |
| Test | `backend/tests/modules/knowledge/`, test UI hiện có trong `frontend/tests/ui/` |

Đọc trước khi chỉnh: [Safety release freeze](SAFETY_RELEASE_FREEZE.md). Áp dụng kiểm tra/review theo phạm vi thay đổi thực tế; không tự công bố qua safety gate chỉ vì test IR pass.

## 9. Deliverables người nhận phải bàn giao

- Code pipeline chạy được từ upload đến top 5 IR, trạng thái triển khai rõ ràng (offline / staging / production).
- Cấu hình mặc định, cách chạy, model revisions và giới hạn rerank.
- Dataset đánh giá và manifest nguồn; file kết quả từng câu, metric tổng, latency p50/p95.
- Báo cáo ablation giữa đọc/chunking, nhãn kho và retrieval; nêu cả kết quả giảm.
- Evidence kiểm thử upload → xem trước → duyệt → search, thiết kế kho/định tuyến đã chọn, chuyển phiên bản và rollback.
- Danh sách file thay đổi, lệnh test và kết quả thực tế; xác nhận hash/vector cũ được bảo toàn.
- Các mục chưa đạt và khuyến nghị giữ baseline nếu cần. Không commit/push/deploy hoặc thay corpus đang dùng nếu chưa nằm trong phạm vi bàn giao được cho phép.

## 10. Tài liệu và artifact tham chiếu

- [Báo cáo PDF–IR](BAO_CAO_PDF_IR_20261210.md)
- [Các bước xây dựng pipeline PDF–IR](BAO_CAO_CAC_BUOC_XAY_DUNG_PIPELINE_PDF_IR.md)
- [Đánh giá ALL dùng chung hai kho](BAO_CAO_IR_ALL_SHARED_20261210.md)
- [Hướng dẫn pipeline thử nghiệm hiện có](PIPELINE_PDF_IR.md) — có ví dụ rerank50 lịch sử, không phải cấu hình mục tiêu của bàn giao này.
- [Kết quả baseline/config trước](../Data/ir_pipeline_eval/20261210/final_eval/comparison.json)
- [Tổng hợp đối chiếu ALL](../Data/ir_pipeline_eval/20261210/all_shared/summary.json)

Hai file vector gốc cần bảo toàn:

```text
Data/embedded_rag_chunks_bge_m3.json
Data/seeds/embedded_rag_chunks_bge_m3.json
SHA-256: 738b9539e5f9cb86b5a26b0b28765528179f5c2f06425f122d3eb78eddc822ad
```

**Ngoài phạm vi:** sinh câu trả lời LLM, orchestrator hội thoại, TEMPLATE/ACTION executor, cache hội thoại và thay đổi luật triage bệnh nhân. Không dùng kết quả IR làm bằng chứng thay cho kiểm định các phần này.
