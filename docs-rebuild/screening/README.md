# Sàng lọc hen — bộ quy tắc A06

File quy tắc: [asthma_v1.yaml](asthma_v1.yaml). **Trạng thái: căn cứ hướng dẫn BYT QĐ 1851, GINA 2023, NHLBI và NAC Australia Asthma Action Plan; chưa có bác sĩ thẩm định.** Đồ án dùng dữ liệu mô phỏng, không dùng cho người bệnh thật.

## Căn cứ

| Nguồn | Dùng cho |
|---|---|
| NHLBI Asthma Action Plan (NIH Pub. 20-HL-5251) | Khung ba vùng xanh/vàng/đỏ theo triệu chứng; dấu hiệu nguy hiểm (khó nói/khó đi, tím môi); PEF vàng < 80% |
| NAC Australia Asthma Action Plan (2023) | Đánh giá chỉ bằng triệu chứng khi không có PEF; dấu hiệu nguy hiểm: cắt cơn đỡ ít/không đỡ, nặng lên rất nhanh; cần cắt cơn lại trong 3 giờ là cơn nặng; triệu chứng buổi sáng |
| BYT 1851 + GINA 2023, kế hoạch hành động (trang PDF 41) | PEF đỏ < 60%; dùng lại cắt cơn trong 3 giờ |
| BYT 1851 Bảng 10 (trang PDF 45) | SpO₂ đỏ < 90%, vàng 90–95%; lơ mơ, lẫn lộn |
| GINA 2023 Bảng 4 (trang PDF 13) = BYT 1851 Bảng 3 (trang PDF 15), bộ 4 câu kiểm soát hen trong 4 tuần | R16 (**suy luận**: quy đổi sang 7 ngày, coi "kiểm soát một phần" là VÀNG); làm nguồn phụ cho R13, R14 |

Nguyên tắc chọn ngưỡng: mỗi ngưỡng truy được về một nguồn. Khi các nguồn lệch nhau (NHLBI đỏ < 50%, BYT/GINA < 60%) thì chọn ngưỡng thận trọng hơn. Ngưỡng nào là suy luận cho bối cảnh ở nhà được đánh dấu `gia_dinh: true` (SpO₂ vàng và R16).

**Kế hoạch bệnh nhân được ưu tiên.** Nếu `care_plans.noi_dung.nguong` có ngưỡng riêng do bác sĩ ghi, engine dùng ngưỡng đó, trong khoảng `cho_phep` của mỗi tham số. Như vậy hệ thống thực thi kế hoạch của bác sĩ, còn ngưỡng mặc định chỉ dùng khi kế hoạch không ghi.

## Thay đổi so với bản đề xuất đầu

- SpO₂ đỏ từ 92% thành **90%**, theo BYT Bảng 10.
- Bỏ quy tắc "> 4 nhát cắt cơn/24 giờ" vì không tìm thấy nguồn; `so_nhat_cat_con` vẫn được lưu để theo dõi.
- Triệu chứng tách thành `ho`, `kho_khe`, `tuc_nguc` (theo NHLBI); `han_che_van_dong` thành `hoat_dong` 3 mức.
- `kho_tho = khi_nghi` từ VANG thành **DO** (NHLBI: "Very short of breath"); `noi_tung_tu` đổi thành `kho_noi_kho_di`.
- Thêm R08 (không làm được việc thường ngày), R09 (vàng kéo dài 24 giờ), R16 (bộ câu hỏi 7 ngày).
- Theo NAC Australia: thêm R17 (nặng lên rất nhanh); R15 (cắt cơn lại trong 3 giờ) nâng từ VANG lên **DO**; thêm trường `trieu_chung_sang` vào R13.
- **Một mức ĐỎ duy nhất**, hướng dẫn cấp cứu (gọi 115 / đến viện ngay). NHLBI và NAC tách "gọi bác sĩ" với "dấu hiệu nguy hiểm → cấp cứu"; đồ án gộp theo hướng thận trọng để đơn giản. Đánh đổi: vài ca như PEF 55% nhận hướng dẫn mạnh hơn mức hướng dẫn gốc.

## Chia việc A12 ↔ A06

```
Lời kể chat ──A12 (LLM)──▶ du_lieu {tim_moi: true, kho_tho: kho_noi_kho_di, ...}
Form check-in ────────────▶ du_lieu {pef: 310, spo2: khong_co_thiet_bi, ...}
                                   │
                                   ▼
                           A06 + asthma_v1.yaml (tất định)
                                   │
                                   ▼
                screening_results {ket_qua, ly_do: [R05, R13], rule_version}
```

Nhánh khẩn trong chat: A12 phát hiện dấu hiệu nguy hiểm thì hiển thị hướng dẫn khẩn **ngay**, không chờ trích xuất đủ trường. A06 vẫn chạy sau để ghi kết quả và mở hồ sơ.

Các danh sách từ khóa của screener cũ (`backend/app/clinical_agents/screener/symptom_screener.py`) chuyển thành ca kiểm thử trích xuất cho A12, xem [CHORES_FOR_SONNET.md](../CHORES_FOR_SONNET.md) việc 3.

## Ca kiểm thử tối thiểu

Giả sử `chi_so_nen.pef = 400`, kế hoạch không ghi đè ngưỡng. "Triệu chứng bình thường" nghĩa là `kho_tho = khong`, `ho`, `kho_khe`, `tuc_nguc`, `thuc_giac_dem`, `trieu_chung_sang` đều `false`, `hoat_dong = binh_thuong`.

| # | Đầu vào | Kỳ vọng | Quy tắc |
|---|---|---|---|
| 1 | pef 220 (55%) | DO | R05 |
| 2 | pef 280 (70%), triệu chứng bình thường | VANG | R10 |
| 3 | pef 320 (đúng 80%), triệu chứng bình thường | XANH | Mốc 80% thuộc xanh |
| 4 | spo2 89 | DO | R04 |
| 5 | spo2 92, pef 380, triệu chứng bình thường | VANG | R11 |
| 6 | spo2 95, pef 380, triệu chứng bình thường | XANH | Mốc 95% thuộc xanh |
| 7 | tim_moi true, mọi trường khác thiếu | DO | R02, không cần trường khác |
| 8 | cat_con_khong_do true, pef chua_do | DO | R06 |
| 9 | kho_tho khi_nghi | DO | R07 |
| 10 | thuc_giac_dem true, các triệu chứng khác bình thường, pef 380 | VANG | R13 |
| 11 | so_nhat_cat_con 8, triệu chứng bình thường, pef 380 | XANH | Không còn quy tắc theo số nhát |
| 12 | so_ngay_cat_con_7n 3, triệu chứng bình thường, pef 380 | VANG | R16 |
| 13 | pef chua_do, các triệu chứng chua_tra_loi | CHUA_DU_DU_LIEU | — |
| 14 | pef 300, **không có chỉ số nền**, triệu chứng bình thường | XANH | Nhóm triệu chứng đủ; R05/R10 không đánh giá |
| 15 | pef 300, không có chỉ số nền, thiếu `hoat_dong` | CHUA_DU_DU_LIEU | Nhóm triệu chứng chưa đủ |
| 16 | kho_khe true; lần sàng lọc trước của đợt là VANG cách đây 26 giờ, chưa có XANH | DO | R09 |
| 17 | pef 260 (65%); kế hoạch ghi `nguong.pef_do_pct = 70` | DO | R05 dùng ngưỡng của bác sĩ |
| 18 | kế hoạch ghi `nguong.spo2_do = 80` (ngoài khoảng 88–94) | Bỏ qua ghi đè, dùng 90, ghi cảnh báo | — |
| 19 | nang_len_nhanh true | DO | R17 |
| 20 | can_cat_con_lai_3h true, triệu chứng bình thường, pef 380 | DO | R15 |
| 21 | trieu_chung_sang true, các triệu chứng khác bình thường, pef 380 | VANG | R13 |

## Còn mở (ghi vào phần giới hạn của báo cáo)

1. Chưa có bác sĩ thẩm định ngưỡng và câu hướng dẫn.
2. Chưa có quy tắc theo xu hướng (PEF giảm dần nhiều ngày); R09 chỉ xét vùng vàng kéo dài.
3. Bộ quy tắc chỉ cho người lớn và trẻ từ 12 tuổi.
