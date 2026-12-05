# Design system AfterCare

Mục tiêu: giao diện trông như **công cụ lâm sàng**, không như mẫu giao diện sinh tự động. Các quy tắc tham khảo
[unslop-anything](https://github.com/erkamyaman/unslop-anything) (MIT), viết lại cho dự án này.

- Token: `frontend/src/styles/tokens.css` (nguồn duy nhất của màu, cỡ chữ, bo góc, bóng đổ, khoảng cách).
- Component dùng chung: `frontend/src/styles/base.css` (tiền tố `.ui-`).
- Kiểm tra tự động: `cd frontend && npm run lint:design` (thoát mã 1 nếu còn lỗi; `--strict` coi cả token cũ là lỗi).

## 1. Nguyên tắc

1. **Nội dung đi trước khung.** Nhóm bằng khoảng trắng và đường kẻ mảnh (`--ds-line`), không bọc mỗi nhóm trong một thẻ
   có viền + bo góc. Chỉ dùng `.ui-surface` khi một khối thật sự phải tách khỏi nền (ngăn chi tiết, hộp thoại). Không lồng thẻ trong thẻ.
2. **Màu có nghĩa.** Nền trắng, chữ gần đen, **một** màu nhấn (`--ds-accent`) cho hành động chính / liên kết / mục đang chọn.
   Đỏ / vàng / xanh lá **chỉ** cho vùng hen và trạng thái, và **luôn kèm chữ** ("Đỏ", "Khẩn", "Quá hạn 2 ngày").
   Nếu không có gì lỗi, trễ hay xong thì không có gì màu đỏ / vàng / xanh lá.
3. **Phân cấp bằng chữ, không bằng trang trí.** Thang cỡ: 12 / 13 / 14 / 16 / 20 / 24 / 32 px, hai độ đậm (400, 600).
   Số dùng `tabular-nums`, mã định danh dùng font mono. Tiêu đề viết thường, không in hoa giãn cách.
4. **Một bo góc** 6px (8px cho hộp thoại). Nhãn viên thuốc (pill) chỉ cho trạng thái.
5. **Không bóng đổ** trừ vật nổi (menu, hộp thoại, thông báo): `--ds-shadow-overlay`.
6. **Chuyển động ít:** không phóng to / nhấc khi rê chuột, không nhấp nháy lặp vô hạn, không `transition: all`.
   Mọi hiệu ứng tắt theo `prefers-reduced-motion`.
7. **Trung thực:** lỗi tải hiển thị là lỗi (không phải "chưa có dữ liệu"); không số liệu bịa; nút ghi đúng việc nó làm
   ("Ký biên bản & đóng hồ sơ", không "Gửi").
8. **Phần tử thật:** hành động là `<button>`, điều hướng là `<a href>`; nhãn `<label>` thật cho mọi ô nhập
   (không dùng placeholder làm nhãn); có `:focus-visible`.

## 2. Hai mật độ

| | Nhân viên (mặc định) | Bệnh nhân (`data-density="comfortable"`) |
|---|---|---|
| Chữ thân | 14px | 16px |
| Chiều cao ô nhập / nút | 36px | 44px |
| Chiều cao hàng | 40px | 48px |
| Độ rộng trang tối đa | 1320px | 1120px |

Đặt `data-density="comfortable"` trên phần tử gốc của cổng bệnh nhân; component tự đổi theo biến.
Cổng bệnh nhân được phép "ấm" hơn: danh sách thuốc / lịch đo dùng thẻ có viền (`.ui-card-list`) vì người bệnh quét theo từng mục;
cổng nhân viên giữ danh sách hàng và bảng.

## 3. Token chính

| Nhóm | Token |
|---|---|
| Chữ | `--ds-text-xs…2xl`, `--ds-weight-regular/strong`, `--ds-font-sans/mono` (font hệ thống) |
| Trung tính | `--ds-bg`, `--ds-bg-sunken`, `--ds-bg-hover`, `--ds-text`, `--ds-text-2`, `--ds-text-3`, `--ds-line`, `--ds-line-strong` |
| Nhấn | `--ds-accent`, `--ds-accent-hover`, `--ds-accent-soft`, `--ds-on-accent` |
| Trạng thái | `--ds-{danger,warn,ok}-{text,fill,bg,line}` — vùng Đỏ / Vàng / Xanh |
| Hình khối | `--ds-radius`, `--ds-radius-lg`, `--ds-radius-pill`, `--ds-border`, `--ds-shadow-overlay` |
| Khoảng cách | `--ds-space-1…8` = 4, 8, 12, 16, 24, 32, 48, 64 |
| Mật độ | `--ds-body`, `--ds-control-h`, `--ds-row-h`, `--ds-page-max`, `--ds-gutter` |

Tailwind được ánh xạ vào token (`@theme inline` trong tokens.css): `rounded-*`, `text-*`, `font-*`, `shadow-*` tự theo hệ thống.
Không dùng giá trị tùy ý (`text-[13px]`, `bg-[#...]`), `uppercase`, `tracking-*`, `animate-pulse`, gradient, `backdrop-blur`.

## 4. Component (`base.css`)

| Cần | Dùng |
|---|---|
| Khung trang | `.ui-page`, `.ui-page-title`, `.ui-page-lead` |
| Mục nội dung | `.ui-section` + `.ui-section-head` + `.ui-section-title` (kẻ mảnh phía trên, không hộp) |
| Nút | `.ui-btn` + `-primary` / `-danger` / `-ghost`, `-sm`, `-icon`, `-block`; `.ui-link` |
| Form | `.ui-field` > `.ui-label` + `.ui-input`/`.ui-select`/`.ui-textarea` + `.ui-help`/`.ui-error`; `.ui-form-grid`; `.ui-choice` |
| Tab | `.ui-tabs` > `.ui-tab[aria-selected]` + `.ui-count` (`.is-alert`) |
| Bảng | `.ui-table-wrap` > `.ui-table` (đầu bảng dính, `td.num`) |
| Danh sách hàng | `.ui-list` > `li` > `.ui-list-row` (thay cho thẻ xếp chồng) |
| Danh sách thẻ (chỉ cổng bệnh nhân) | thêm `.ui-card-list` vào `.ui-list`: mỗi mục thuốc/lịch đo là thẻ có viền + thanh nhấn trái; `.is-done` xanh, `.is-overdue` vàng |
| Nhãn–giá trị | `dl.ui-kv` |
| Trạng thái | `.ui-status` + `-danger` / `-warn` / `-ok` / `-info` / `-solid-danger` |
| Thông báo trong trang | `.ui-callout` + `-danger` / `-warn` / `-ok` / `-info` |
| Rỗng | `.ui-empty` (nói rõ chuyện gì + làm gì tiếp) |
| Hộp thoại | `.ui-scrim` > `.ui-dialog` > `-head` / `-body` / `-foot`; `.ui-toast` |
| Phụ trợ | `.ui-num`, `.ui-mono`, `.ui-muted`, `.ui-small`, `.ui-visually-hidden`, `.ui-spin` |

CSS riêng của một màn hình chỉ lo **bố cục** (grid, cột, khoảng cách giữa các khối) và dùng token; không định nghĩa lại nút,
ô nhập, nhãn trạng thái.

## 5. Kiểm tra trước khi giao

1. `npm run lint:design` = 0 lỗi cho file đã sửa.
2. Ảnh chụp ở 1440 và 390 px: không cuộn ngang ở 375, nội dung không tràn.
3. Phép thử "che logo": màn hình này có thể là app ngân hàng / to-do không? Nếu có — vẫn còn là giao diện mặc định.
