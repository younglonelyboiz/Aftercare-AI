# Pipeline PDF đến IR: thiết kế và kế hoạch thực hiện

Người dùng yêu cầu nghiên cứu và xây pipeline tự động từ tài liệu upload đến IR,
hướng tới vượt bộ cũ; nghi ngờ chất lượng Docling. Đây là quyền triển khai và
thử nghiệm, không phải quyền ghi đè vector/DB hay công bố chất lượng chưa đo.

## Quyết định

- Giữ nguyên baseline 192 chunk và snapshot benchmark 2026-12-09.
- Đối chiếu Docling đã lưu với PyMuPDF/PDFium và OCR tiếng Việt trên trang lỗi.
- Xây extractor độc lập, có provenance theo trang và cảnh báo chất lượng.
  Không dùng câu hỏi/gold để sửa văn bản hay quyết định ranh giới chunk.
- Chunk theo đoạn/câu với ngữ cảnh đủ lớn, giữ bảng; tránh heading rời như thử
  nghiệm trước. Thử parent/child retrieval để tìm đoạn nhỏ nhưng trả đủ ngữ cảnh.
- Kiểm tra candidate recall trước khi rerank; so baseline với candidate pool rộng
  hơn và tổ hợp xếp hạng. Không nhét đáp án gold vào candidates.
- Chia 50 câu theo quy tắc cố định 30 dev / 20 validation trước khi thử cấu hình.
  Toàn bộ tập đã từng được xem/đánh giá: validation này KHÔNG phải holdout độc lập.
- Giữ nguyên proxy COVER để đối chiếu lịch sử, bổ sung đánh giá ID chính xác trên
  corpus cũ và kiểm tra nguồn PDF. Không biến nhãn tự gán thành ground truth.
- Tích hợp bộ xử lý mới dưới lựa chọn cấu hình rõ ràng khi có đủ kiểm thử; không
  tự ingest lại corpus đang chạy hoặc đổi default chỉ vì điểm trên tập nhỏ tăng.

## Các bước và kiểm chứng

1. Audit các bộ đọc: lưu text/ảnh/hash, kiểm tra hai lỗi đã biết và so toàn corpus.
2. Xây extractor/chunker + CLI build artifact; test PDF thật và các biên bảng,
   mất chữ, trang rỗng, token/metadata, embedding trả thiếu kết quả.
3. Chạy benchmark BGE-M3/BM25/RRF/reranker có log từng câu, manifest, phiên bản,
   hash đầu vào; chọn cấu hình trên dev rồi đánh giá validation.
4. Hoàn thiện pipeline chạy tài liệu mới và adapter cho upload hiện có, test
   luồng gọi; viết hướng dẫn chạy và báo cáo số đo, nêu rõ điều gì chưa cải thiện.
5. Review độc lập và chạy lại kiểm chứng phù hợp. Không commit/push.

## Nguồn kỹ thuật

- Docling OCR example: https://github.com/docling-project/docling/blob/main/docs/examples/full_page_ocr.py
- Docling pipeline options: https://docling-project.github.io/docling/reference/pipeline_options/
- Sentence Transformers retrieval/rerank: https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html
- Reranking evaluation: https://www.sbert.net/docs/package_reference/cross_encoder/evaluation.html

Các API triển khai đối chiếu với thư viện cài local; tài liệu online có thể mới hơn.
