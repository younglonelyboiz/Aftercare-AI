# Phạm vi gói bàn giao PDF–IR

Nhánh bàn giao giữ:
- File target, các báo cáo PDF–IR chính và hướng dẫn pipeline.
- Mã nguồn extraction/chunking/IR, adapter metadata upload và unit test liên quan.
- CLI tạo PDF/chunk/index và dependency tùy chọn.
- Kết quả tổng hợp cuối: `20261210/final_eval/{comparison,summary,benchmark_manifest,split}.json` và `20261210/all_shared/{summary,manifest}.json`.

Đã bỏ khỏi commit: vector `.npz`, bản sao chunk/page JSON, điểm rerank/cache và trace từng câu, ảnh/PDF kiểm thử, các lần thử trung gian và script thí nghiệm lịch sử. Các file này vẫn còn ở workspace gốc, không bị xóa dữ liệu.

Các báo cáo giữ số liệu đã đo và giới hạn phương pháp. Đường dẫn artifact/lệnh benchmark trong báo cáo là hồ sơ lịch sử, không cam kết tái chạy nguyên phép đo chỉ từ gói gọn này. Manifest giữ hash/revision để đối chiếu khi cần bàn giao thêm artifact cụ thể.

CLI `pipeline.quality_ir` và `pipeline.ir_search` vẫn được giữ để người nhận xây corpus/index mới từ PDF nguồn và model local. Dùng thư mục output mới; không ghi đè bộ cũ. Phương pháp đó chỉ là đề xuất tham khảo.
