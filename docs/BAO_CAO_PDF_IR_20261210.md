# Báo cáo PDF → IR — 2026-12-10

## Kết luận

Đã có pipeline chạy từ PDF gốc đến index và truy vấn độc lập, đồng thời có adapter cho
bước đọc/chunk trong UI upload. Cải thiện được Hit@5; chưa chứng minh pipeline đọc mới
vượt bộ cũ toàn diện, đặc biệt Hit@1 và MRR. Chưa đổi pipeline mặc định của chatbot.

| Bộ dữ liệu và IR | Hit@1 | Hit@3 | Hit@5 | MRR@5 | Candidate hit |
|---|---:|---:|---:|---:|---:|
| 192 chunk, baseline15 | 60% | 76% | 84% | 0.6847 | 88% |
| 192 chunk, child50_blend | 56% | 82% | 92% | 0.6963 | 98% |
| 203 chunk đọc lại PDF, child50_blend | 46% | 82% | 88% | 0.6273 | 100% |

Số liệu trên là 50 câu, có QueryRouter, COVER ≥0.5. Baseline được chạy lại trong cùng
harness/model/cấu hình giới hạn token; không phải đo trực tiếp API production.
Với 192 chunk còn tính đúng ID golden: kết quả trùng số liệu proxy trong lần chạy này.

## Docling có lỗi đọc hay không?

Có bằng chứng cụ thể, nhưng không phải mọi vấn đề IR đều do Docling:

1. BYT trang PDF 15: Docling mất câu “Giới hạn bất kỳ hoạt động nào do hen?”.
   Thử default, tắt cell matching và đổi backend PDFium đều mất dòng này.
   Log default ghi 10/73 PDF cells không khớp hàng/cột nên bị loại khỏi bảng.
   PyMuPDF đọc được câu; kiểm thử trên PDF thật và bản chunk cuối xác nhận giữ lại.
2. BYT trang PDF 42: lớp chữ mất ký tự X trong “Xác định”. Các reader text layer đều
   có thể gặp cùng lỗi; OCR ảnh trang cung cấp bằng chứng khôi phục chữ đầu.
   Bản cuối giữ cả chữ Docling và đoạn native bổ sung đã sửa, kèm audit; không xóa
   bản đọc bất đồng để giả định một reader luôn đúng.
3. Thử PyMuPDF thuần (177 chunk) đọc tốt hơn ở lỗi cụ thể nhưng Hit@5 router chỉ 70%.
   Bộ Docling HybridChunker 282 trong cache đạt 78% với cấu hình chọn trên development.
   Do đó không thể kết luận đổi reader hoặc tăng số chunk sẽ tự tăng chất lượng retrieval.

Bản cuối có 203 chunk; 188 chunk mang cảnh báo.
Cảnh báo nhiều vì bộ đối chiếu thận trọng, bao gồm khác biệt bố cục/chuỗi chữ; không đồng nghĩa
mỗi chunk đó đều sai. Word coverage không phát hiện chắc chắn sai vị trí ô hay một số sai
nhỏ trong bảng dài. Sơ đồ, ảnh trong trang có text và PDF scan phức tạp chưa được đánh giá rộng.

## Phương pháp và giới hạn số đo

- Hai PDF gốc, nhãn kho theo dải trang cấu hình như UI; không lấy text từ page JSON cũ
  để xây corpus mới. Chỉ dùng page JSON cũ cho tái tạo baseline và đối chiếu nhãn trang.
- BGE-M3 và bge-reranker-v2-m3; revision, GPU, package version, input hash lưu trong manifest.
  Cả embedding và reranker giới hạn 1024 token; bảng/parent dài vẫn có nguy cơ bị cắt khi chấm điểm.
- Sáu cấu hình định trước: baseline15, wide50, wide50_blend, wide50_rrf, child50,
  child50_blend. Chọn theo development Hit@5, rồi MRR@5, rồi Hit@1.
- 30 development / 20 validation theo hash cố định. Đây là tập 50 câu đã từng được xem,
  KHÔNG phải holdout độc lập. Mọi cấu hình và kết quả từng câu được giữ lại.
- COVER = số bigram chung với gold / số bigram của candidate. Đây là proxy từ chunk cũ,
  có thiên lệch theo cách chia chunk; chưa phải đánh giá chuyên gia cho corpus mới.
- Không chèn gold vào ứng viên, không dùng LLM tự chấm để gọi là ground truth.
- Candidate hit chỉ hỏi có ít nhất một kết quả được proxy coi là đúng trong pool;
  không phải recall toàn bộ tài liệu liên quan.
- Benchmark dùng chung pool điểm reranker để tiết kiệm tính toán. Không dùng thời gian
  này để khẳng định latency production. Pool 50 thường tốn hơn baseline 15.
- Không đánh giá chất lượng câu trả lời cuối, độ an toàn lâm sàng hoặc hiệu quả trên tài liệu chưa thấy.

## Kiểm tra độ nhạy và sai số

- Giữ bộ 192: tăng top-5 ở 4 câu, giảm ở 0 câu so với baseline; chênh lệch +8%. Bootstrap 95% mô tả: [+2%, +16%].
  COVER 0.3: Hit@1 60%, Hit@5 94%, MRR 0.7357.
  COVER 0.7: Hit@1 56%, Hit@5 92%, MRR 0.6963.
- Đọc PDF mới: tăng top-5 ở 4 câu, giảm ở 2 câu so với baseline; chênh lệch +4%. Bootstrap 95% mô tả: [-6%, +14%].
  COVER 0.3: Hit@1 56%, Hit@5 92%, MRR 0.7007.
  COVER 0.7: Hit@1 46%, Hit@5 86%, MRR 0.6190.

Bootstrap trên tập đã dùng chọn cấu hình chỉ mô tả độ biến thiên, không chứng minh ý nghĩa
thống kê hoặc khả năng tổng quát hóa. Cần relevance labels độc lập theo trang/đoạn và câu hỏi
mới trước khi quyết định thay corpus đang dùng.

## Những gì đã triển khai và kiểm chứng

- Extractor Docling + native + OCR thận trọng, giữ bằng chứng và cảnh báo.
- Chunker legacy dùng chung; default vẫn tái tạo đúng toàn bộ 192 record. Nhánh mới tắt
  sửa từ theo regex legacy và giữ cả trang ngắn/native-only.
- Module IR parent/child, BM25, RRF, reranker và CLI index/search cùng dùng một implementation.
- Upload adapter opt-in; kiểm tra số vector, chiều 1024 và giá trị finite trước ingest.
- API và UI xem chunk hiển thị thông tin cần đối chiếu; HTTP response được kiểm thử.
- 26 kiểm thử knowledge đạt; frontend production build đạt. Review độc lập đã xác nhận
  các lỗi mất bảng, mất đoạn ngắn và mất audit được sửa.
- Chạy CLI build từ hai PDF thật; chạy CLI index và query riêng để kiểm tra artifact sử dụng được.

Phần IR mới hiện chạy ở CLI/benchmark, CHƯA nối vào PgVectorRetriever của chatbot.
Bật extractor mới trong UI chỉ thay bước đọc/chunk, không tự áp dụng cấu hình IR mới.
UI hiện tự hiện tài liệu sau ingest; cảnh báo chưa phải một cổng duyệt nội dung.

## Bảo toàn bộ cũ và tái lập

Không ghi database, không ingest lại hoặc xóa vector cũ. Hai file
`Data/embedded_rag_chunks_bge_m3.json` và `Data/seeds/embedded_rag_chunks_bge_m3.json`
vẫn cùng hash:

`738b9539e5f9cb86b5a26b0b28765528179f5c2f06425f122d3eb78eddc822ad`

Hướng dẫn chạy: [PIPELINE_PDF_IR.md](PIPELINE_PDF_IR.md).
Artifact cuối: `Data/ir_pipeline_eval/20261210/final_pdf`, `final_eval`, `final_index`.
`final_eval/comparison.json` chứa mọi cấu hình; `per_query.json` chứa từng câu;
`summary.json` chứa độ nhạy và so sánh cặp; `benchmark_manifest.json` lưu nguồn/model/hash.
Các lần thử 188/203 chunk trước đó vẫn được giữ, không thay bằng kết quả cuối.

Thiết kế retrieve → rerank tham khảo [Sentence Transformers](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html).
Tùy chọn OCR đối chiếu với [Docling](https://github.com/docling-project/docling/blob/main/docs/examples/full_page_ocr.py).
Các kết luận lỗi PDF và số điểm trong báo cáo dựa trên phép thử local, không suy từ tài liệu thư viện.

## Đánh giá bổ sung: ALL dùng chung hai kho

Đã đo offline phương án router tự gán kho chunk, ALL được tìm từ cả hai kho. Với `child50_blend`, Hit@5 bộ 192 giảm 92% → 88%, bộ PDF 203 giảm 88% → 86%. Chưa áp dụng thay đổi vào production. Xem [báo cáo đối chiếu đầy đủ](BAO_CAO_IR_ALL_SHARED_20261210.md), gồm baseline15, split development/validation và audit các ca giảm.

> Gói Git bàn giao đã lược bỏ artifact trung gian và dữ liệu sinh ra. Báo cáo này ghi nhận lần chạy lịch sử; các đường dẫn local và lệnh benchmark lịch sử có thể cần artifact ngoài nhánh. Xem [phạm vi gói bàn giao](../Data/ir_pipeline_eval/README_HANDOFF.md).
