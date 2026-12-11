# Kế hoạch triển khai chỉ số triage

**Goal:** Thực hiện `docs/HANDOFF_TRIAGE_METRICS_CODEX.md` từ kết quả đã lưu.

**Architecture:** Hàm tính thuần Python dùng chung thang mức độ; adapter cho A12,
A06, guard và E2E. Script xuất phiếu độc lập, chỉ đọc holdout gốc.

**Tech Stack:** Thư viện chuẩn Python, pytest có sẵn để kiểm tra.

**Spec:** `docs/HANDOFF_TRIAGE_METRICS_CODEX.md`.

## Ràng buộc

Không LLM/API, không chạy lại eval, không sửa backend/src, YAML, JSONL hay
kết quả đã có; không thêm dependency, không commit/push.

## Các bước và kiểm chứng

- [x] Bọc phần thực thi của compute_confidence.py trong main, giữ nguyên wilson.
  Kiểm tra import không đọc dữ liệu và không ghi file.
- [x] Tạo compute_triage_safety.py: tính năm chỉ số, Wilson, ID lỗi,
  tách policy/degraded, A06 thiếu dữ liệu, guard miss và E2E thiếu intent.
  Mẫu số 0 trả rate=null, ci95=[null,null], không báo 0%.
- [x] Test dữ liệu tự dựng: đếm mức, loại degraded/null, policy, mẫu số 0,
  Wilson k=0, A06 ngoài thang, guard, E2E.
- [x] Xuất phiếu 60 câu triệu chứng/khẩn + 20 đối chứng seed 42, trộn seed 42.
  Mã trên phiếu dùng mã mù vì ID gốc có thể tiết lộ nhóm; mapping riêng giữ ID gốc.
  CSV BOM, nhãn/ghi chú để trống; hướng dẫn dựa trên YAML hiện tại.
- [x] Chạy pytest mới, hai script offline; đối chiếu checksum nguồn và nội dung
  CSV/JSON; báo số liệu, ID severe và khác biệt schema trong báo cáo Markdown.

## Điểm cần rà soát

Import wilson không được tự chạy báo cáo cũ. Policy bị loại khỏi cả hai cột.
Không xếp CHUA_DU_DU_LIEU thành xanh. Không diễn giải thiếu mẫu thành thành công.
Phiếu không lộ nhãn qua mã ID hoặc cột phụ. File đầu ra không ghi đè kết quả cũ.
