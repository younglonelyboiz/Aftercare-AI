# Thử nghiệm chunking 2026-12-09

Thử nghiệm độc lập theo yêu cầu người dùng; không phải thay đổi production.
Thiết kế do trợ lý lựa chọn: so sánh 192 chunk cũ, 282 chunk Docling đã lưu,
và chunk theo heading/đoạn/câu với ngân sách 400/512 token trên cùng page JSON cũ.
Không sinh ground truth bằng LLM; đánh giá 50 câu chỉ dùng nhãn COVER cũ,
phải gọi là proxy. Không sửa dữ liệu gốc, DB, nhãn gold hay bằng chứng lịch sử.

Kế hoạch:
- [x] Trích PDF bằng PDFium, lưu hash nguồn và ảnh trang đối chiếu.
- [x] Tạo chunk thử nghiệm bảo toàn văn bản, giữ nguyên bảng, kế thừa nhãn trang.
- [x] Chạy dense bge-m3 + BM25 + RRF + reranker cho mọi cấu hình.
- [x] Đánh giá không routing và router production, xuất kết quả từng câu.
- [x] Kiểm tra các trường hợp thắng/thua, ghi báo cáo và giới hạn.

Kết quả cuối và lệnh chạy lại: [REPORT.md](REPORT.md). Hai cấu hình cuối có
347/327 chunk. Kiểm tra độc lập đã rà soát code; `verify_experiment.py` xác nhận
hash đầu vào/code, bảo toàn token toàn trang và bảng, nhãn trang và 400 kết quả.

Chunk thử nghiệm là artifact dẫn xuất; không phải dữ liệu y khoa mới hoặc nhãn
đã thẩm định. Bảng/câu quá dài được giữ nguyên và thống kê vượt budget thay vì
cắt mất ý. Giới hạn trang vẫn được giữ để không trộn nhãn an toàn; đây là một
biến kiểm soát, chưa giải quyết đoạn văn xuyên trang.
