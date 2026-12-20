# Checklist nhiệm vụ — Aftercare-AI

Cập nhật: 05/12/2026 · nhánh `feat/rebuild-backend-src`

## 1. Phần mềm (backend + frontend)

- [x] Backend FastAPI + SQLAlchemy + Alembic + pgvector chạy hoàn chỉnh (DB dev `aftercare_rebuild`, DB test `aftercare_rebuild_test`)
- [x] Luồng end-to-end thật: xuất viện → check-in vùng đỏ → điều dưỡng nhận ca → chuyển bác sĩ → bác sĩ quyết định → điều dưỡng ký đóng → gia hạn / kết thúc đợt
- [x] Đồ thị chat LangGraph 8 node (`classify_input`, `canned_reply`, `symptom_intake`, `query_cache_lookup`, `retrieve`, `generate_answer`, `output_guard`, `finalize`)
- [x] Node `retrieve` chọn tool theo luật (không gọi LLM lập kế hoạch); Plan Cache + planner LLM để dành cho hướng phát triển (ADR-002 hoãn)
- [x] LLM gateway qua LangChain: OpenRouter (`ChatOpenAI`) ưu tiên, Gemini dự phòng
- [x] Node dễ (phân loại ý định, trích triệu chứng) dùng model nhỏ `LLM_FAST_MODEL` = `openai/gpt-4o-mini`; câu trả lời dùng `openai/gpt-4o`
- [x] A12 giữ LLM (không BERT / Jev)
- [x] Chatbot chỉ hiện cho bệnh nhân (backend `/chat` từ chối nhân viên)
- [x] Tài liệu kiến trúc cập nhật (C3, C4, ADR-002, backend structure, hướng dẫn chạy)
- [x] Backend 234 test pass, `lint-imports` 3 contract giữ nguyên
- [x] Đã push nhánh `feat/rebuild-backend-src` (tới commit `353e9fc`)

## 2. Đánh giá (`docs-rebuild/EVALUATION_REPORT.md`)

- [x] Tập holdout mới: 150 câu intent, 100 câu policy, 100 câu trích triệu chứng (`tests/eval/holdout/`)
- [x] Harness A12 sửa: ghi đúng model thật, macro-F1, recall khẩn cấp, so sánh trước/sau lưới cờ đỏ
- [x] A12 intent: dev 100%, holdout 95,3%, không sót ca khẩn cấp (30/30)
- [x] A12 trích triệu chứng: dev 82,9%, holdout 84,5% theo trường
- [x] PolicyChecker regex: dev P 0,94 / R 0,85; holdout P 0,92 / **R 0,16** (quá khớp tập dev — đã ghi trung thực)
- [x] A06 sàng lọc: 57/57
- [x] Output Guard: tập 120 ca, chặn 60/60 câu xấu, 0/60 chặn oan
- [x] Query cache: khớp benchmark 235/235
- [x] Chat E2E 30 câu trên DB test: 76,7% đúng nhánh, p50 3,0 s, ~0,0049 USD/tin
- [x] Sửa lỗi tìm ra khi đánh giá: Output Guard chặn oan khi trích dẫn nằm cùng dòng (7/16 → 9/16 câu trả lời được)
- [x] Langfuse tự cài (`infra/langfuse`, cổng 3000): trace từng node + token từng lần gọi LLM
- [x] Commit `11f9d88` (chưa push)

## 3. Giao diện điều dưỡng (thiết kế lại)

- [x] Tab theo dõi riêng: Tất cả bệnh nhân · Ca mới · Đang xử lý · Chờ bác sĩ · Cần ký đóng (có số đếm)
- [x] Tab chính là bảng xếp theo mức độ (Đỏ → Vàng → Xanh → Chưa đo, ca chưa nhận lên trước)
- [x] Ngăn chi tiết: hồ sơ đang mở + thao tác trên cùng, rồi check-in gần nhất, PEF 14 ngày, kế hoạch
- [x] Dải cảnh báo chỉ hiện khi còn ca khẩn chưa ai nhận
- [x] Bỏ tên bệnh nhân gắn cứng, mã UUID, ô tên điều dưỡng giả trong biên bản
- [x] Sửa lỗi cả trang nháy "Đang khởi động…" và mất tab mỗi khi chọn bệnh nhân

## 4. Design system cho toàn web

- [x] Token `--ds-*` (`frontend/src/styles/tokens.css`), ánh xạ sang theme Tailwind
- [x] Component dùng chung `.ui-*` (`frontend/src/styles/base.css`): nút, ô nhập, tab, bảng, danh sách, nhãn trạng thái, thông báo, hộp thoại `<dialog>`
- [x] Quy tắc thiết kế: `docs-rebuild/DESIGN_SYSTEM.md` (tham khảo unslop-anything)
- [x] Script kiểm tra `npm run lint:design`: từ 825 lỗi → **0 lỗi, 0 cảnh báo** (kể cả `--strict`)
- [x] Font hệ thống, gỡ 2 gói font web
- [x] Hai mật độ: nhân viên gọn (14px), bệnh nhân thoải mái (16px, nút 44px)
- [x] Chuyển đổi 4 cổng: đăng nhập + header + quản trị + chatbot · điều dưỡng · bác sĩ · bệnh nhân
- [x] Cổng bệnh nhân giữ thẻ thuốc có viền (`.ui-card-list`) theo góp ý
- [x] Test UI mock: 24 pass, 7 skip; test E2E thật (`discharge-live`) pass
- [x] Trang so sánh trước / sau: artifact claude.ai + file `docs/design-handoff/aftercare-truoc-sau.html`

## 5. Nhắn tin nhân viên ↔ bệnh nhân

- [x] Dùng chung `chat_messages`: thêm vai trò `nhan_vien`, cột `nguoi_gui_id`, `ma_ho_so` (migration `0002`, vẫn 18 bảng)
- [x] `GET/POST /cases/{ma}/messages`: điều dưỡng đang giữ ca, hoặc bác sĩ phụ trách khi ca chờ bác sĩ; ca đóng thì khóa
- [x] Bệnh nhân trả lời qua `/chat`: khi ca còn mở, tin đi tới nhân viên, trợ lý không trả lời (trừ cờ đỏ)
- [x] Bệnh nhân thấy tên người gửi (Trợ lý AI / Điều dưỡng · tên / Bác sĩ · tên) và nhận thông báo `tin_nhan_moi`
- [x] Khung `CaseChat` trong ngăn chi tiết điều dưỡng và màn quyết định của bác sĩ (tải lại mỗi 15 giây)
- [x] Thêm bước nhắn tin vào `demo-live`; chạy trên hệ thống thật: pass (46 giây)

## 6. Demo

- [x] Kịch bản demo `docs-rebuild/DEMO_SCRIPT.md` (7 màn: xanh → vàng → đỏ → điều dưỡng → bác sĩ), có nguồn tham khảo
- [x] Bấm "Đã thực hiện" ở nhắc thuốc giờ ghi lần dùng thuốc (`medication_logs`); trước đây chỉ đánh dấu đã đọc, nên tuân thủ luôn 0%
- [x] Bảng duyệt 12 ca `UNSURE`: `tests/eval/holdout/REVIEW_UNSURE.md`: đã chốt, đổi 3 nhãn (HP-007, HP-060, HP-093); số liệu policy holdout không đổi
- [x] Liều thuốc seed đã duyệt (An, Long): hết `TODO(review)`

## 7. Lịch tái khám và thuốc uống (09/12/2026)

- [x] Lịch tái khám trên `care_episodes` (`tai_kham_luc`, `noi_tai_kham`, `ghi_chu_tai_kham`, migration `0004`, vẫn 18 bảng); API đặt/đổi/hủy cho bác sĩ phụ trách; `care_events` `DAT_LICH_TAI_KHAM` / `HUY_LICH_TAI_KHAM`
- [x] W01 nhắc tái khám trước 3 ngày, 1 ngày, 2 giờ (`nhac_tai_kham`); đồng hồ demo nhảy được tới mốc nhắc tái khám
- [x] Giao diện: form xuất viện có lịch hẹn; bảng "Bệnh nhân tôi phụ trách" có cột và nút tái khám; trang tổng quan bệnh nhân hiện lịch, nơi khám, dặn dò
- [x] Mỗi thuốc có "Từ ngày" / "Đến ngày" trong form xuất viện; ngoài khoảng này không nhắc và không nhận ghi liều; chatbot đọc được ngày dùng thuốc
- [x] Output Guard `OUT-STOP-MED` và `POL-MED-STOP` bắt thêm thuốc uống (prednisolone, methylprednisolone, medrol, montelukast, singulair, theophylline). Đo lại: Output Guard 60/60, 0/60 chặn oan; PolicyChecker holdout 0,92 / 0,16 (không đổi)
- [x] Seed Mai có Montelukast 10mg 21:00; `DEMO_SCRIPT.md` cập nhật
- [ ] Seed lại DB dev để có Montelukast (`python -m scripts.seed_rebuild`)
- [x] Báo cáo: đưa tái khám (`UC-FU-01`) vào Mở đầu, Chương I, 3.1, Hình 0.1, 3.1, 4.3, Bảng 4.2, 4.4, 5.4, 6.1, B.1
- [ ] Báo cáo: chưa có ngày bắt đầu/kết thúc thuốc và thuốc uống
- [x] Cache Guard v4: thêm `populations`, `conditions`; log lý do chặn; tập gài bẫy 40 câu (B1 lọt 18/40 → 1/40, lạc quan); kết quả `benchmarks/cache/results/2026-12-16-guard-v4/`
- [x] output_guard tối giản: còn 4 luật; trích dẫn tính lại theo tài liệu thực sự dùng; lưu ý y tế ra frontend; prompt cho phép diễn đạt lại
- [x] Trích dẫn có `document_tag` / `document_name` / `pdf_page` từ backend (mọi nhánh); xem PDF cả tài liệu tải lên đã duyệt; kiểm bằng Playwright `citations-live`
- [x] OUT-GROUNDING bỏ qua dòng tiêu đề và câu "không đề cập / tham vấn bác sĩ" (có điều kiện)
- [ ] Chạy lại eval RAG, agent, e2e sau khi đổi prompt / output_guard (E2E-16 lỗi `AGENT:llm_error` chưa rõ nguyên nhân)
- [ ] Cập nhật phần viết đồ án về cache Guard v4 và output_guard

## Còn chờ

- [x] Commit `258dc05` (backend) + `a21ee7a` (frontend); phần tải tri thức / đồng hồ demo của phiên khác để nguyên chưa commit
- [ ] Cập nhật ảnh mẫu 2 test đăng nhập: `npx playwright test shell --update-snapshots` (chờ quyết định ai chạy)
- [ ] Bật chia sẻ công khai cho trang trước / sau (đăng nhập đúng tài khoản chủ sở hữu trên claude.ai)
- [x] Sửa lỗi Ventolin: thuốc `khi_can` giờ là `RELIEVER_MED`, hiện ở mục "Thuốc cắt cơn (dùng khi cần)"
- [x] Lý do ca cho điều dưỡng: `GET /cases` trả `ma_sang_loc`, `ma_tin_nhan`, `ly_do_lam_sang`; frontend hiện lý do lâm sàng (backend 235 test pass)
- [x] Duyệt nhãn tập holdout (các ca ghi `UNSURE`) trước khi đưa vào luận văn
- [x] Chạy lại test live `demo-live` sau thay đổi giao diện
- [x] Chuẩn bị demo: liều seed đã duyệt, kịch bản `DEMO_SCRIPT.md`
- [ ] Báo cáo đồ án + slide
