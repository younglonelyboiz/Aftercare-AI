# Báo cáo tổng kết: Pipeline PDF → IR (2026-12-14)

Nhánh: `feat/ir-cc-fusion-prefilter`. Tài liệu tham chiếu: [TARGET_PIPELINE_PDF_DEN_IR.md](TARGET_PIPELINE_PDF_DEN_IR.md), số liệu chi tiết ở [BAO_CAO_THUC_NGHIEM_E1_E8_20261211.md](BAO_CAO_THUC_NGHIEM_E1_E8_20261211.md) (mục 7–11).

## 1. Phạm vi và cách đánh giá

Pipeline gồm hai giai đoạn:

- **Giai đoạn 1 – Từ PDF ra chunk:** bóc text/bảng từ PDF, chia chunk, gán kho (KHO_1/KHO_2).
- **Giai đoạn 2 – Truy hồi (IR):** router chọn kho → dense (bge-m3, pgvector) + BM25 → trộn điểm (fusion) → rerank (bge-reranker-v2-m3) → bỏ trùng → top 5.

Cách đánh giá:

- Bộ câu hỏi: `Data/golden_dataset_v2.json` (50 câu, có chunk đáp án).
- Chỉ số: Hit@1/3/5 (%), MRR@5.
- Tiêu chí đúng: **page relevance**, tức kết quả nằm đúng tài liệu và đúng trang với đáp án. Tiêu chí này công bằng khi so các cách chia chunk khác nhau, vì ID chunk thay đổi theo cách chia.
- Script: `Data/ir_pipeline_eval/20261211_experiments/scripts/run_all_experiments.py` và các thư mục `20261212_*`.
- File dữ liệu gốc (`Data/embedded_rag_chunks_bge_m3.json`, `Data/seeds/...`) được kiểm tra SHA sau mỗi lần chạy và không bị thay đổi.

**Giới hạn:** chỉ có 50 câu, nên chênh lệch vài điểm % (1–2 câu) chưa có ý nghĩa thống kê (McNemar p≈0,5). Các kết luận dưới đây là định hướng, chưa phải bằng chứng chắc chắn.

## 2. Giai đoạn 1 – Các phương pháp đã thử

| Phương pháp | Mô tả | Kết quả | Kết luận |
|---|---|---|---|
| Chia theo trang (cách cũ, 192 chunk) | Mỗi trang một chunk, bảng giữ nguyên, đoạn quá 1200 ký tự thì tách theo đoạn văn | Mốc so sánh | Giữ |
| Upload mới `verified_docling` (208 chunk) | Docling bóc markdown theo trang, PyMuPDF bổ sung text gốc, rồi chia theo trang như cách cũ | Phủ 100% text của đáp án; độ dài text so với cũ 1,01. Ở k10: H@1 60 / H@5 82 / MRR .700. Ở k15: 62 / 88 / .734, tương đương cách cũ | **Chốt làm mặc định cho upload** |
| Thay ngưỡng kích thước chunk | Thử nhiều ngưỡng | 1200 ký tự cho kết quả tốt nhất | Giữ 1200 |
| Sửa text (repair) | Nối dòng gãy, chuẩn hoá ký tự | Không đổi chỉ số | Không dùng |
| Lưu 2 bản (expert dual-store) | Lưu thêm bản text chuyên môn | Không cải thiện | Không dùng |
| Docling HybridChunker | Chia chunk theo cấu trúc của Docling | Không tốt hơn chia theo trang | Chỉ để tuỳ chọn (opt-in) |
| Chia chunk bằng LLM | Phân tích trên giấy, không chạy thử | Tốn chi phí, khó tái lập, có rủi ro làm sai nội dung y khoa | Không dùng |
| Thiếu OCR / trang chỉ có ảnh | Trước đây pipeline bị dừng | Nay chuyển thành cảnh báo `ocr_unavailable_review` / `image_page_no_text_review` để admin xem lại | Giữ |

**Chốt giai đoạn 1:** chia theo cấu trúc trang, `verified_docling` làm mặc định, chunk tối đa 1200 ký tự, không overlap. Không chia bằng LLM.

## 3. Giai đoạn 2 – Các phương pháp đã thử

### 3.1 Bảng kết quả (page relevance, 50 câu)

| Cấu hình | Corpus | Rerank top | H@1 | H@3 | H@5 | MRR@5 |
|---|---|---|---|---|---|---|
| RRF (cách cũ) | cũ 192 | 10 | 64 | 80 | 86 | .727 |
| **RRF + D2Q** | cũ 192 | 10 | **68** | **84** | **90** | **.766** |
| RRF | cũ 192 | 15 | 64 | 78 | 84 | .717 |
| RRF + D2Q | cũ 192 | 15 | 68 | 82 | 88 | .761 |
| CC (α=0.75) | cũ 192 | 15 | 68 | 80 | 90 | .758 |
| RRF | upload 208 | 10 | 60 | 82 | 82 | .700 |
| RRF + D2Q | upload 208 | 10 | 64 | 86 | 88 | .747 |
| RRF | upload 208 | 15 | 62 | 86 | 88 | .734 |

### 3.2 Đánh giá từng phương pháp

- **Fusion RRF (k=60):** trộn dense và BM25 theo thứ hạng; ổn định và không cần tinh chỉnh. *Giữ làm mặc định.*
- **Convex Combination (CC):** chuẩn hoá min-max rồi lấy trọng số α·dense + (1−α)·BM25. Kết quả ngang RRF + D2Q nhưng phải chỉnh α. *Để tuỳ chọn qua `IR_FUSION=cc`, không bật mặc định.*
- **Doc2Query (D2Q):** LLM (gemini-2.5-flash-lite) sinh tối đa 5 câu hỏi kiểu bệnh nhân cho mỗi chunk. Các câu này chỉ được ghép vào text của BM25, không thay đổi nội dung trả về cho người dùng. Đây là thay đổi duy nhất **cải thiện đều ở mọi cấu hình**: H@1 +4, H@5 +2 đến +6, MRR +0,04. Ví dụ TC50: không có D2Q thì đáp án nằm ngoài top 5; có D2Q thì đáp án lên hạng 1. *Chốt bật mặc định.*
- **Lọc trước chunk đã duyệt (prefilter):** chỉ tìm trong những chunk thuộc tài liệu đã duyệt. Đây là yêu cầu về tính đúng (không lộ bản nháp hay bản đã thu hồi), không phải để tăng điểm. *Giữ.*
- **Rerank toàn bộ ứng viên rồi mới bỏ trùng theo nội dung:** tránh việc top 5 chứa các chunk trùng nhau. *Giữ.*
- **Số ứng viên đưa vào rerank (10 hay 15):** gần như không khác nhau. Trên server CPU dùng 10 để nhanh hơn.

### 3.3 Phân tích lỗi còn lại (cấu hình RRF + D2Q, k10)

- Router chọn sai kho: **0 câu**.
- Đáp án không lọt vào danh sách ứng viên: **4 câu** (TC21, 41, 42, 45).
- Đáp án có trong ứng viên nhưng rerank xếp sai thứ tự: **14 câu**. Đây là điểm nghẽn chính.

**Chốt giai đoạn 2:** router → dense + BM25 (có D2Q) → RRF → rerank bge-reranker-v2-m3 → bỏ trùng → top 5, với prefilter chunk đã duyệt.

## 4. Quy trình upload và duyệt tài liệu (đã triển khai)

- Upload xong, tài liệu ở trạng thái **Chờ duyệt** (NHAP), chưa xuất hiện trong chatbot.
- Khi duyệt, hệ thống kiểm tra index đã đủ chưa (`index_problems`); thiếu thì từ chối duyệt.
- Mỗi lần duyệt tăng `phien_duyet`, nên cache cũ tự hết hiệu lực.
- Phiên bản: bản cũ chuyển sang HET_HIEU_LUC. Có thể **quay lại bản trước** (rollback). Nếu bản mới xử lý lỗi, bản cũ vẫn giữ nguyên.
- Admin có thể sửa nội dung chunk (chỉ với chunk chưa active); khi sửa, chunk được embed lại và gắn lại hash. Admin cũng có thể xem và xoá câu hỏi D2Q.
- D2Q chạy tự động khi upload. Nếu LLM lỗi 5 lần liên tiếp mà chưa thành công lần nào, D2Q tự ngắt và upload vẫn tiếp tục.
- API mới: `POST /documents/{ma}/approve`, `POST /rollback`, `PUT /chunks/{id}/content`, `PUT /chunks/{id}/questions`.
- Dữ liệu hiện có: 192 chunk cũ đã đăng ký (BYT 81, GINA 111) và đã nạp 794 câu hỏi D2Q (script `backend/scripts/load_d2q_questions.py`).

Kiểm thử: bộ test đầy đủ có Postgres đạt 339 passed, 1 skipped (trong đó 9/9 test tích hợp cho upload qua); import-linter 3/3 contract qua; frontend build qua.

## 5. Cấu hình chốt

| Thành phần | Lựa chọn | Biến môi trường |
|---|---|---|
| Bóc PDF | `verified_docling` + chia theo trang, tối đa 1200 ký tự | mặc định |
| Câu hỏi bổ sung | D2Q bật | `KNOWLEDGE_D2Q=1`, `IR_D2Q=1` (mặc định; đặt 0 để tắt) |
| Fusion | RRF k=60 | `IR_FUSION=rrf` (mặc định) |
| Rerank | bge-reranker-v2-m3, 10 ứng viên trên CPU | `RERANK_CANDIDATES=10` |
| Truy hồi | prefilter chunk đã duyệt, bỏ trùng, top 5 | — |

## 6. Hướng tiếp theo (chưa làm)

1. Cải thiện rerank (nhóm 14 câu bị xếp sai thứ tự): thử reranker mạnh hơn hoặc fine-tune.
2. Câu hỏi không lọt vào ứng viên (4 câu): thử viết lại truy vấn hoặc HyDE, thêm overlap giữa các chunk.
3. Xây bộ câu hỏi đánh giá độc lập, có người duyệt, để kết luận có ý nghĩa thống kê.
4. Đo độ trễ trên máy chủ thật; cài tesseract OCR cho trang chỉ có ảnh.
5. Thử tay luồng upload → duyệt → hỏi chatbot → rollback trên giao diện web.
