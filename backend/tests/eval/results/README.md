# Kết quả đánh giá A12 (Gemini, gói miễn phí, chạy tuần tự ~8 lượt/phút)

| File | Prompt | Intent (49 ca không có policy) | Trích xuất (80 ca) |
|---|---|---|---|
| a12_20261204_092646.json | intent v1, extract v1 | 49/49 | field acc 0,871; exact 0,750; vi phạm must_not 1 |
| a12_20261204_093736.json | extract v2 (thêm nghĩa trường theo asthma_v1.yaml) | (không chạy lại) | field acc 0,941; exact 0,800; vi phạm must_not 0 |

**Lưu ý phương pháp:** prompt extract v2 được chỉnh SAU KHI xem lỗi trên chính 80 ca này, nên các số trên là
số liệu **dev**, không phải test độc lập. Cần một tập holdout mới (chưa ai xem) trước khi báo cáo con số cuối.
Intent: 31 ca có policy_hits bị chặn trước nhánh intent nên không chấm; nhóm ngoai_pham_vi thuần (n=0) chưa có ca.
