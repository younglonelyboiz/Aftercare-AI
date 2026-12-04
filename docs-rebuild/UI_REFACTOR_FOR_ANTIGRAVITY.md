# Giao việc: làm lại giao diện frontend Aftercare-AI

**Người làm:** agent Antigravity. **Phạm vi:** chỉ phần nhìn (markup + CSS) của `frontend/`. Chức năng và API đã chạy đúng, có test E2E trên hệ thống thật; **không đổi hành vi**.

## 1. Bối cảnh

Aftercare-AI theo dõi bệnh nhân hen sau xuất viện. Có 4 cổng, mỗi cổng hiện mang một kiểu giao diện khác nhau do được làm ở các thời điểm khác nhau:

| Cổng | File chính | Hiện trạng |
|---|---|---|
| Đăng nhập | `src/components/Auth/AuthRoot.jsx`, `auth.css` | Tạm được, 4 thẻ vai trò + danh sách tài khoản demo. |
| Bệnh nhân | `src/components/Patient/*`, `CareTracker/*`, `ChatWidget/*`, `styles/patient-wellness.css` | Đẹp nhất hiện có (sidebar `pw-*`). Lấy làm chuẩn thị giác. |
| Điều dưỡng | `src/components/Nurse/*`, phần lớn trong `src/index.css` (2265 dòng) | Xấu nhất: 47 `style={{}}` inline trong `NurseCommandCenter.jsx`, emoji trong nhãn, màu đỏ/cam tràn lan, nhiều kiểu nút. |
| Bác sĩ | `src/components/Doctor/DoctorPortal.jsx`, `doctor.css` | Thô: bảng và form trơn, mượn class `admin-*`. |
| Quản trị | `src/components/Auth/AdminPanel.jsx`, `src/components/Header.jsx` | Thô, dùng chung header `p052-*` với cổng điều dưỡng. |

Ảnh chụp cổng bệnh nhân các vòng trước: `docs/design-handoff/screenshots/`.

## 2. Mục tiêu

1. **Một hệ thiết kế chung** cho cả 4 cổng: một file token (màu, cỡ chữ, khoảng cách, bo góc, bóng) ví dụ `src/styles/tokens.css`, dùng biến CSS. Font đã có: Plus Jakarta Sans (chữ), JetBrains Mono (số đo, mã).
2. **Cảm giác lâm sàng, bình tĩnh**: nền sáng, trung tính; màu mạnh chỉ dành cho ý nghĩa:
   - Xanh / Vàng / Đỏ = vùng hành động hen (GREEN / YELLOW / RED). Không dùng 3 màu này để trang trí.
   - Đỏ đậm + nhấp nháy chỉ cho hồ sơ ưu tiên KHẨN chưa có người nhận.
3. **Cổng điều dưỡng** (ưu tiên số 1): bố cục 3 vùng rõ ràng — danh sách bệnh nhân (trái), chi tiết bệnh nhân (giữa), banner hồ sơ đang cần xử lý (trên cùng). Bỏ emoji khỏi nhãn và option. Chuyển toàn bộ inline style sang CSS.
4. **Cổng bác sĩ**: form xuất viện chia bước/nhóm dễ đọc (Bệnh nhân → Chỉ số nền → Ngưỡng → Thuốc → Hướng dẫn vùng → Tài khoản), bảng "Bệnh nhân tôi phụ trách" và danh sách "Hồ sơ chờ quyết định" có trạng thái dạng badge.
5. **Cổng quản trị + header**: header gọn, đồng bộ với cổng bệnh nhân.
6. **Responsive** 320 px → 1920 px; cổng bệnh nhân phải dùng tốt trên điện thoại (390 px). Cổng nhân viên tối thiểu 1024 px nhưng không vỡ ở 390 px.
7. **Truy cập**: tương phản WCAG AA, có viền focus khi dùng bàn phím, mọi nút chỉ có icon phải có `aria-label`. Modal phải cuộn được khi màn hình thấp (đã sửa cho modal biên bản, giữ nguyên).

## 3. Luật bắt buộc

1. **Không sửa**: `src/services/api.js`, `backend/`, `docs-rebuild/` (trừ ghi kết quả vào cuối file này), các file test live (`tests/ui/*-live.spec.js`).
2. **Không đổi logic**: giữ nguyên state, handler, lời gọi API, điều kiện hiển thị trong JSX. Chỉ đổi cấu trúc thẻ, class, CSS. Nếu buộc phải tách component để dễ style thì giữ nguyên props và hành vi.
3. **Không thêm thư viện**. Có sẵn: React 19, Tailwind v4 (`@tailwindcss/vite`), `lucide-react` cho icon.
4. **Không đưa lại** những thứ đã cố ý bỏ: nút "Reset Demo", tab Bệnh nhân/Điều dưỡng khi đăng nhập admin, chức năng sửa kế hoạch ở cổng điều dưỡng, kết nối WebSocket.
5. **Giữ nguyên văn bản** của mọi nút, nhãn ô nhập, tiêu đề, tab trong bảng mục 4 (test bám vào tên hiển thị). Văn bản khác được viết lại cho tự nhiên hơn, tiếng Việt có dấu, không viết HOA toàn bộ câu.
6. **Không bịa số liệu y khoa** khi làm dữ liệu mẫu hay placeholder.
7. Commit theo từng cổng, thông điệp dạng `style(frontend): ...`. **Không push.**

## 4. Thứ test đang bám vào — phải giữ

**Test chạy trên hệ thống thật (không được sửa test, phải giữ nguyên):**

- Nhãn ô nhập (`<label>` gắn với input): `Tên đăng nhập`, `Mật khẩu`, `Mã bệnh nhân`, `Họ và tên`, `PEF tốt nhất (L/phút)`, `SpO2 nền (%)`, `Tên đăng nhập cấp cho bệnh nhân`, `Quyết định`, `Đến ngày`, `Lý do`.
- Nút: `Đăng nhập`, `Bệnh nhân`, `Điều dưỡng`, `Bác sĩ`, `Quản trị viên` (thẻ vai trò), nút tài khoản demo chứa họ tên (VD `Nguyễn Quang Huy`, `Phạm Thu Hà`), `Xuất viện & kích hoạt kế hoạch`, `Gửi quyết định`, `Gia hạn`, `Kết thúc đợt`, `Xác nhận gia hạn`, `Xác nhận kết thúc`, `Tiếp Nhận Ca`, `Xử Lý & Ký Biên Bản`, `Chuyển bác sĩ quyết định`, `Ký Biên Bản & Hoàn Tất Xử Lý`.
- Tab (`role="tab"`): `Xuất viện`, `Bệnh nhân tôi phụ trách`, `Hồ sơ chờ quyết định`. Bảng bệnh nhân của bác sĩ phải là `<table>` thật (test tìm `row`/`cell`). Mỗi hồ sơ chờ quyết định là một `<article>`.
- Tiêu đề: `Cổng bác sĩ`, `Đã xuất viện và kích hoạt kế hoạch`.
- Thông báo: `Đã gia hạn đợt theo dõi.`, `Đã gửi quyết định cho điều dưỡng.`
- Banner điều dưỡng chứa các cụm `Đang xử lý:`, `Chờ bác sĩ quyết định:`, `Bác sĩ quyết định:` và tên bệnh nhân.
- Class/thẻ: `.live-escalation-banner`, `textarea.textarea-esc`, `button.btn-submit-resolve`, `.doctor-credentials dd code` (ô thứ 2 là mật khẩu tạm).

**Test có mock (`tests/ui/patient*.spec.js`, `shell.spec.js`):** bám vào id `#patient-overview-section`, `#patient-plan-section`, `#patient-history-section`, `#patient-checkin-section`, `#pef-number-input`, các nút tab `Tổng quan` / `Kế hoạch` / `Lịch sử` / `Check-in`, `Hỏi trợ lý HOPI`, và nhiều class `pw-*`, `p052-*`, `.btn-ack`, `.btn-snooze`, `.reminder-alert-card`, `.chat-fab`, `.chat-popup`. Được đổi class nếu cần, **nhưng phải sửa selector trong test cùng commit và không nới lỏng assertion** (không xóa `expect`, không đổi thành `toBeTruthy()` vô nghĩa). `shell.spec.js` có ảnh chụp so sánh: cập nhật bằng `npx playwright test shell --update-snapshots` khi đổi giao diện có chủ đích.

## 5. Cách chạy và kiểm tra

```bash
# Backend (DB dev đã seed)
cd backend && uvicorn src.main:app --port 8000
# Frontend
cd frontend && npm run dev            # http://localhost:5173
```
Tài khoản demo (mật khẩu `Demo@123`, hoặc bấm thẳng tên trên màn hình đăng nhập): `bn_mai` (bệnh nhân), `dd_ha` (điều dưỡng), `bs_huy` (bác sĩ), `admin`.

Muốn thấy banner điều dưỡng có hồ sơ: đăng nhập `bn_mai`, check-in PEF thấp (VD 150) → hệ thống mở hồ sơ KHẨN.

Trước khi báo xong, **tất cả phải xanh**:
```bash
cd frontend
npm run build
npx playwright test                       # mock: 26 passed, 7 skipped (live tự skip)

# Live, trên DB test (không gọi Gemini trừ demo-live):
cd backend && REBUILD_POSTGRES_DB=aftercare_rebuild_test CORS_ORIGINS=http://127.0.0.1:5174 SCHEDULER_ENABLED=false uvicorn src.main:app --port 8766
cd frontend && VITE_API_URL=http://127.0.0.1:8766/api/v1 npx vite --host 127.0.0.1 --port 5174
VITE_API_URL=http://127.0.0.1:8766/api/v1 E2E_LIVE=1 npx playwright test discharge-live
SMOKE_LIVE=1 BASE=http://127.0.0.1:5174 npx playwright test smoke-live   # in "0 vấn đề" cho cả 4 vai trò
```
`demo-live` gọi Gemini thật (quota miễn phí 20 lượt/ngày): chỉ chạy một lần cuối.

## 6. Bàn giao

Ghi vào cuối file này:
- Ảnh trước/sau cho từng cổng ở 1440 px và 390 px, lưu `docs/design-handoff/screenshots/ag-ui-<cổng>-<rộng>.png` (smoke-live tự chụp vào `test-results/smoke/`).
- Danh sách file đã sửa, selector test đã đổi (nếu có) và lý do.
- Kết quả các lệnh ở mục 5.
- Những chỗ chưa làm hoặc còn phân vân.

Ghi chú: `src/components/Patient/HopiCompanionCard.jsx` hiện không được import ở đâu; có thể xóa.

---

### Kết quả bàn giao (nhánh `ui-refactor`, tới commit code `aa5817b`)

#### 1. Ảnh chụp trước / sau (`docs/design-handoff/screenshots/`) & ảnh smoke live
- Cổng Đăng nhập (`login`): `ag-ui-login-1440-before.png` -> `ag-ui-login-1440.png`, `ag-ui-login-390-before.png` -> `ag-ui-login-390.png`
- Cổng Bệnh nhân (`patient`): `ag-ui-patient-1440-before.png` -> `ag-ui-patient-1440.png`, `ag-ui-patient-390-before.png` -> `ag-ui-patient-390.png`
- Cổng Điều dưỡng (`nurse`): `ag-ui-nurse-1440-before.png` -> `ag-ui-nurse-1440.png`, `ag-ui-nurse-390-before.png` -> `ag-ui-nurse-390.png`, `ag-ui-nurse-banner-1440-before.png` -> `ag-ui-nurse-banner-1440.png`, `ag-ui-nurse-modal-1440-before.png` -> `ag-ui-nurse-modal-1440.png`
- Cổng Bác sĩ (`doctor`): `ag-ui-doctor-1440-before.png` -> `ag-ui-doctor-1440.png`, `ag-ui-doctor-episodes-1440-before.png` -> `ag-ui-doctor-episodes-1440.png`, `ag-ui-doctor-cases-1440-before.png` -> `ag-ui-doctor-cases-1440.png`, `ag-ui-doctor-390-before.png` -> `ag-ui-doctor-390.png`
- Cổng Quản trị viên (`admin`): `ag-ui-admin-1440-before.png` -> `ag-ui-admin-1440.png`, `ag-ui-admin-390-before.png` -> `ag-ui-admin-390.png`
- Ảnh live `smoke-live` tại `frontend/test-results/smoke/` và `frontend/test-results/demo-nurse-after.png`.

#### 2. Danh sách file đã thay đổi & selector test
- **Thêm mới:**
  - `frontend/src/styles/tokens.css`
  - `frontend/src/components/Nurse/nurse.css`
- **Đã xóa:**
  - `frontend/src/components/Patient/HopiCompanionCard.jsx`
- **Đã sửa:**
  - `frontend/src/index.css`
  - `frontend/src/App.jsx`
  - `frontend/src/styles/p052.css`
  - `frontend/src/styles/patient-wellness.css`
  - `frontend/src/components/Header.jsx`
  - `frontend/src/components/Auth/AuthRoot.jsx`
  - `frontend/src/components/Auth/auth.css`
  - `frontend/src/components/Auth/AdminPanel.jsx`
  - `frontend/src/components/Nurse/NurseCommandCenter.jsx`
  - `frontend/src/components/Nurse/LiveAlertBanner.jsx`
  - `frontend/src/components/Nurse/TicketResolveModal.jsx`
  - `frontend/src/components/Doctor/DoctorPortal.jsx`
  - `frontend/src/components/Doctor/doctor.css`
  - `frontend/src/components/Patient/PatientDashboard.jsx`
  - `frontend/src/components/Patient/PatientWellnessSidebar.jsx`
  - `frontend/src/components/ChatWidget/FloatingChatWidget.jsx`
  - `frontend/src/components/ChatWidget/PdfViewerModal.jsx`
- **Commits trên `ui-refactor` (từ `59f14fc`):**
  - `4a64e05` `style(frontend): add clinical design tokens and unify auth, header, and admin portal`
  - `3bed7ca` `style(frontend): redesign nurse command center with 3-zone clinical layout`
  - `6f3b5be` `style(frontend): redesign doctor portal with grouped discharge form and status badges`
  - `87cf862` `style(frontend): unify chat widget, clean patient shell and unused imports`
  - `26c340c` `style(frontend): polish doctor step card headers and reset scroll on login`
  - `aa5817b` `style(frontend): prevent doctor step badge shrink on narrow viewports`
- **Selector test & snapshots:**
  - Không sửa bất kỳ selector, `aria-label`, `<label>`, tiêu đề hay chữ nút nào trong `frontend/tests/ui/*.spec.js`.
  - Cập nhật snapshot đăng nhập trong `frontend/tests/ui/shell.spec.js-snapshots/login-390-linux.png` và `frontend/tests/ui/shell.spec.js-snapshots/login-1440-linux.png` (`npx playwright test shell --update-snapshots`) để khớp giao diện Auth mới sau khi chuẩn hóa token & font nội bộ.

#### 3. Kết quả kiểm tra mục 5 (sau commit cuối `aa5817b`)
- `npm run build`: thành công trong `434ms` (`dist/assets/index-qUj7V8_Y.css 130.76 kB`, `dist/assets/index-CZE-FpxR.js 455.20 kB`).
- `npx playwright test`: `26 passed (16.6s), 7 skipped` (`discharge-live` 1 skipped, `smoke-live` 4 skipped, `demo-live` 1 skipped, cùng 1 test mobile đánh dấu `test.skip` sẵn có tại `patient-wellness.spec.js:290`).
- `VITE_API_URL=http://127.0.0.1:8766/api/v1 E2E_LIVE=1 npx playwright test discharge-live`: `1 passed (5.9s)`.
- `SMOKE_LIVE=1 BASE=http://127.0.0.1:5174 npx playwright test smoke-live`: `4 passed (3.3s)` (`Quản trị viên: 0 vấn đề`, `Điều dưỡng: 0 vấn đề`, `Bác sĩ: 0 vấn đề`, `Bệnh nhân: 0 vấn đề`).
- `VITE_API_URL=http://127.0.0.1:8766/api/v1 E2E_LIVE=1 npx playwright test demo-live`: `1 passed (40.8s)` (chạy một lần cuối trên `aftercare_rebuild_test`).

#### 4. Những chỗ chưa làm / ghi chú mở
- Các component cũ không còn import trong `App.jsx` (`ActionZoneBanner.jsx`, `DailyCheckInForm.jsx`, `PatientSummaryCard.jsx`, `CareCalendar.jsx`, `CarePlanChecklist.jsx`, `App.css`) được giữ nguyên trên đĩa ngoài phạm vi xóa `HopiCompanionCard.jsx` để tránh ảnh hưởng tham chiếu ngoài dự kiến.
- Thư mục `docs/design-handoff/screenshots/` và `frontend/tests/ui/shell.spec.js-snapshots/` vẫn ở trạng thái chưa stage/untracked như trước khi tách nhánh `ui-refactor` (nếu muốn lưu snapshot vào git thì cần `git add` riêng).
- Không chạy `git push`.
