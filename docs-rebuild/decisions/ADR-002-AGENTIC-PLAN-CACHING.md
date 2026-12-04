# ADR-002 — Agentic Plan Caching

Ngày: 03/12/2026. Trạng thái: **Hoãn sang hướng phát triển** (04/12/2026): bản v1 chọn tool theo luật cố định trong node `retrieve` vì 3 tool hiện có suy ra được từ intent; code plan cache giữ ở `planning/` nhưng chưa nối vào đồ thị.

## 1. Bối cảnh

A09 điều phối hỏi đáp như một agent: mỗi lượt gọi LLM để lập kế hoạch các bước (đọc kế hoạch chăm sóc, tra tài liệu, tra log thuốc, tổng hợp), rồi thực thi và sinh câu trả lời. Nhiều câu hỏi lặp lại cùng *dạng* nhưng khác *dữ liệu*, ví dụ "tối nay tôi uống thuốc gì?" hay "hôm qua tôi đã tick thuốc chưa?". Bước lập kế hoạch tốn một lượt LLM (độ trễ + chi phí) mà kết quả gần như giống nhau.

[ADR-001](ADR-001-TWO-LAYER-QUERY-CACHING.md) cache **câu trả lời cuối** và chỉ áp dụng cho kiến thức chung, nên không giúp được câu hỏi cá nhân.

## 2. Quyết định

Thêm **A17 — Agentic Plan Cache**: cache **mẫu kế hoạch thực thi** (plan template) theo intent và từ khóa nhiệm vụ, không cache câu trả lời. Khi hit, hệ thống bỏ bước LLM lập kế hoạch, điền tham số từ ngữ cảnh hiện tại rồi chạy các bước như bình thường. Dữ liệu bệnh nhân luôn được đọc mới qua tool có kiểm tra quyền, Output Guard vẫn chạy.

| | A16 Query Cache (ADR-001) | A17 Plan Cache (ADR-002) |
|---|---|---|
| Lưu | Câu trả lời cuối + nguồn | Chuỗi bước (tool + tham số dạng placeholder) |
| Áp dụng | Chỉ `kien_thuc_chung` | `kien_thuc_chung` và `ca_nhan_ke_hoach` |
| Hit bỏ qua | Toàn bộ RAG + sinh | Chỉ bước lập kế hoạch |
| Dữ liệu cá nhân | Không | Không trong template; đọc mới khi thực thi |

## 3. Thiết kế

**Template** (`agent_plan_templates.plan_template`):

```json
{
  "steps": [
    {"tool": "get_active_plan", "args": {"ma_dot": "{ctx.ma_dot}"}},
    {"tool": "get_medication_logs", "args": {"ma_dot": "{ctx.ma_dot}", "ngay": "{slot.ngay}"}},
    {"tool": "answer_from_evidence", "args": {"style": "liet_ke_thuoc"}}
  ],
  "slots": {"ngay": {"type": "date", "extract": "rule:relative_date"}}
}
```

**Khóa:** `khoa_plan = hash(intent + task_keywords chuẩn hóa + versions)`, với `versions = {tool_registry, planner_prompt, template_schema}`. `task_keywords` do A12 trích ra (ví dụ `["thuoc", "lich_hom_nay"]`), không phải câu gốc.

**Luồng:**

1. A12 trả intent + `task_keywords`. Intent `khan_cap`, `bao_trieu_chung`, `ngoai_pham_vi` không dùng plan cache.
2. A17 tra exact theo `khoa_plan`. Không có thì tra gần đúng bằng embedding của `task_keywords` (ngưỡng cao, cùng intent).
3. **HIT:** điền placeholder `{ctx.*}` từ ngữ cảnh phiên (đợt, bệnh nhân đang đăng nhập) và `{slot.*}` bằng bộ trích xuất quy tắc; nếu slot không điền được bằng quy tắc thì gọi model nhỏ qua A14 chỉ để điền slot. Kiểm tra template: mọi `tool` nằm trong allowlist, mọi tham số là placeholder hợp lệ. Lỗi bất kỳ → MISS.
4. **MISS:** planner LLM lập kế hoạch như hiện tại.
5. Thực thi từng bước qua tool registry; **mỗi tool tự kiểm tra quyền A02**, không tin template.
6. A15 Output Guard kiểm tra câu trả lời.
7. **Write-back** (chỉ khi MISS và lượt thành công, Output Guard đạt): A17 trừu tượng hóa kế hoạch, thay mọi giá trị cụ thể (uuid, ngày, tên thuốc, số đo) bằng placeholder. Nếu còn giá trị literal không nằm trong allowlist hằng số thì **không lưu**.

**Đánh giá chất lượng template:** đếm `so_lan_dung` / `so_lan_thanh_cong` (thành công = thực thi xong + Output Guard đạt). Tỉ lệ dưới ngưỡng thì đặt `vo_hieu_luc`.

## 4. An toàn

- Template không chứa dữ liệu bệnh nhân; validator bắt buộc trước khi ghi. Do đó template dùng chung giữa các bệnh nhân được, không vi phạm ranh giới của ADR-001.
- Template chỉ quyết định *gọi tool nào*; quyền đọc vẫn kiểm tra khi thực thi. Template "lạ" không thể đọc dữ liệu người khác.
- Không áp dụng cho nhánh khẩn và báo triệu chứng: hai nhánh này đi đường tất định riêng.
- Đổi tool registry hoặc planner prompt thì đổi `versions`, nên khóa cũ tự không khớp; W04 dọn sau.

## 5. Hệ quả

- **Thêm:** bảng `agent_plan_templates` (DB thành 18 bảng); component A17; cột `chat_messages.plan_cache` (`HIT` / `MISS` / `BO_QUA`).
- **C2 không đổi:** dùng PostgreSQL/pgvector sẵn có. Không dùng Redis cho plan cache, vì lượng template nhỏ.
- **Yêu cầu:** A09 phải có tool registry với allowlist và schema tham số. Đây là điều kiện để plan cache an toàn.

## 6. Gate bật

Chạy bộ câu hỏi đánh giá: (a) kết quả thực thi theo template cache khớp với kết quả khi lập kế hoạch mới ≥ 95%; (b) 0 trường hợp template chứa literal dữ liệu cá nhân; (c) 0 trường hợp gọi tool ngoài allowlist; (d) giảm độ trễ p50 của nhánh `ca_nhan_ke_hoach` có ý nghĩa. Số liệu lấy từ `chat_messages.plan_cache`, `do_tre_ms` và Langfuse.

## 7. Tham khảo

Ý tưởng dựa trên hướng "agentic plan caching": tái sử dụng mẫu kế hoạch từ các lần thực thi trước, khớp theo từ khóa nhiệm vụ và điều chỉnh bằng model nhỏ, thay vì cache câu trả lời theo ngữ nghĩa câu hỏi.
