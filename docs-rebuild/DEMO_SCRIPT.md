# Kịch bản demo Aftercare-AI

Dùng khi bảo vệ đồ án, khoảng 15 phút. Mở 3 cửa sổ trình duyệt ẩn danh đặt cạnh nhau: **Bệnh nhân**, **Điều dưỡng**, **Bác sĩ**. Đăng nhập bằng nút tài khoản demo (`DEMO_MODE=true`).

Kịch bản đi theo **một tuần sau xuất viện của bệnh nhân Trần Thị Mai**. Trình tự này giống các nghiên cứu theo dõi hen từ xa và kế hoạch hành động hen chuẩn (CDC, American Lung Association): ngày ổn định thì dùng thuốc duy trì và đo PEF; vùng vàng thì thêm thuốc cắt cơn rồi theo dõi; vùng đỏ thì cấp cứu; chỉ số vượt ngưỡng thì báo cho điều dưỡng, cần thì điều dưỡng chuyển bác sĩ.

## Chuẩn bị

1. Reset DB dev và seed lại theo `HOW_TO_RUN_AND_SEED_DB.md`. Liều thuốc trong `Data/seeds/rebuild_seed.json` đã được duyệt (không còn `TODO(review)`).
2. Chạy backend, frontend. Đăng nhập sẵn Langfuse Cloud (`https://jp.cloud.langfuse.com`) và mở project để xem trace.
3. Nhắc thuốc chỉ hiện đúng giờ trong kế hoạch (Symbicort 08:00 và 20:00, Montelukast 21:00, check-in 19:00). Có hai cách:
   - Demo gần các mốc giờ đó.
   - Dùng đồng hồ demo ở trang Quản trị để đặt giờ giả 07:58.
4. Gửi trước 1 câu kiến thức chung, để lần hỏi lại trong demo trúng query cache.
5. Chạy `E2E_LIVE=1 npx playwright test demo-live` một lần trên DB test.
6. Quay sẵn video toàn bộ kịch bản, phòng khi mạng hoặc API LLM gặp sự cố.

## Màn 1 — Xuất viện: bác sĩ chốt kế hoạch (Bác sĩ · BS. Nguyễn Quang Huy), 1 phút

- Mở kế hoạch đã duyệt của Mai:
  - PEF nền 280 L/phút
  - Thuốc duy trì dạng xịt: **Symbicort 160/4.5, 2 nhát lúc 08:00 và 20:00**
  - Thuốc duy trì dạng uống: **Montelukast 10mg, 1 viên lúc 21:00**
  - Thuốc cắt cơn: **Ventolin (Salbutamol), dùng khi cần**
  - Ngưỡng: vàng < 80%, đỏ < 60% PEF nền
  - Hướng dẫn hành động cho từng vùng
- Mỗi thuốc có ngày bắt đầu và ngày kết thúc. Thuốc uống đợt ngắn (ví dụ Prednisolone 5 ngày) thì ghi ngày kết thúc, hết ngày đó hệ thống ngừng nhắc.
- Ý chính: **ngưỡng, thuốc và liều do bác sĩ chốt**. AI và điều dưỡng chỉ đọc, không sửa được.

## Màn 2 — Ngày ổn định: xịt thuốc và đo PEF (Bệnh nhân · Trần Thị Mai), 2 phút

1. **08:00, nhắc thuốc.** Dải nhắc: "Đến giờ dùng Symbicort 160/4.5 lúc 08:00". Mai xịt thuốc (cầm bình xịt minh họa) rồi bấm **Đã thực hiện**. Lần dùng thuốc được ghi vào nhật ký; ở cửa sổ Điều dưỡng, tỷ lệ tuân thủ 7 ngày của Mai tăng lên.
2. **Tab Kế hoạch.** Chỉ cho hội đồng thấy hai nhóm thuốc tách riêng: *Thuốc kiểm soát duy trì (hằng ngày)* và *Thuốc cắt cơn (dùng khi cần)*.
3. **Hỏi trợ lý cách xịt:** *"Cách xịt thuốc cắt cơn đúng kỹ thuật?"* → các bước có trích dẫn tài liệu Bộ Y tế/GINA (`CHK-…`).
4. **19:00, check-in.** Nhập PEF **260** (93% nền), không có triệu chứng → **Vùng xanh**: "Tiếp tục dùng thuốc như kế hoạch". Không mở hồ sơ nào cho điều dưỡng.
5. Ý chính: ngày bình thường thì hệ thống **không làm phiền nhân viên y tế**. Sàng lọc chạy bằng luật tất định, không dùng LLM.

## Màn 3 — Vùng vàng: thêm thuốc cắt cơn (Bệnh nhân), 2 phút

1. Hôm sau Mai check-in: PEF **200** (71% nền), tích *Thức giấc ban đêm* và *Đã dùng thuốc cắt cơn* → **Vùng vàng**.
2. Màn hình hiện hướng dẫn vùng vàng lấy từ kế hoạch: xịt Ventolin theo chỉ định, tiếp tục Symbicort, theo dõi 20 phút, không đỡ thì làm theo hướng dẫn vùng đỏ.
3. Mai hỏi trợ lý: *"Symbicort của tôi mỗi lần xịt mấy nhát?"* → "2 nhát", dẫn nguồn **Kế hoạch điều trị đã duyệt của bạn**, không lấy từ tài liệu chung.
4. Chuyển sang cửa sổ **Điều dưỡng**: có hồ sơ mức **CAO**, lý do lâm sàng "PEF 71% … < 80%".
5. Ý chính: vùng vàng **vẫn để bệnh nhân tự xử lý theo kế hoạch**, đồng thời báo điều dưỡng biết để theo dõi.

## Màn 4 — Vùng đỏ: khẩn cấp qua trợ lý (Bệnh nhân), 1 phút

- Mai nhắn: *"Tôi xịt Ventolin rồi mà vẫn khó thở đến mức không nói được, môi tím tái"*.
- Hệ thống trả lời ngay hướng dẫn khẩn cấp: gọi 115, dùng thuốc cắt cơn theo kế hoạch, kèm nút **Gọi 115**.
- Hệ thống **tự mở hồ sơ KHẨN** cho điều dưỡng.
- Ý chính: lưới cờ đỏ chạy **trước** LLM. Ở tập holdout, hệ thống không sót ca khẩn cấp nào (30/30).

## Màn 5 — Điều dưỡng tiếp nhận và nhắn bệnh nhân (Điều dưỡng · Phạm Thu Hà), 3 phút

1. Dải cảnh báo đỏ: có ca khẩn chưa ai nhận. Bấm **Xem ca**.
2. Ngăn chi tiết:
   - Lý do lâm sàng: tin nhắn của bệnh nhân
   - Check-in gần nhất: vùng vàng, PEF 200
   - Biểu đồ PEF 14 ngày: thấy rõ PEF tụt từ 260 xuống 200
   - Kế hoạch thuốc
3. Bấm **Nhận ca**. Trong khung *Trao đổi với bệnh nhân*, nhắn: *"Chị Mai ơi, chị đã xịt Ventolin mấy nhát rồi? Điều dưỡng gọi cho chị ngay."*
4. Cửa sổ Bệnh nhân: tin hiện với nhãn **"Điều dưỡng · Phạm Thu Hà"**, khác với tin của "Trợ lý AI". Mai trả lời: *"Dạ em xịt 4 nhát rồi, đỡ hơn chút"*. Trợ lý không chen vào.
5. Cửa sổ Điều dưỡng: câu trả lời hiện ra sau khoảng 15 giây.

## Màn 6 — Chuyển bác sĩ, quyết định, ký đóng, 2 phút

1. Điều dưỡng **chuyển bác sĩ** với ghi chú "PEF 71% → khó thở nặng, đã xịt 4 nhát, đỡ một phần".
2. Bác sĩ thấy hồ sơ chờ quyết định, có thể nhắn trực tiếp cho bệnh nhân. Bác sĩ ghi quyết định, ví dụ: *"Đến khám lại sáng mai, tiếp tục Symbicort 2 nhát × 2 lần/ngày."*
   Sau đó, ở tab *Bệnh nhân tôi phụ trách*, bác sĩ bấm **Hẹn tái khám** cho Mai (giờ, nơi khám, dặn dò). Mai thấy lịch ở trang tổng quan và được nhắc trước 3 ngày, 1 ngày, 2 giờ.
3. Điều dưỡng **ký biên bản đóng hồ sơ**. Khung nhắn khóa lại, bệnh nhân quay về nói chuyện với trợ lý.
4. Ý chính: mọi bước đều ghi nhật ký kiểm toán. AI hướng dẫn và cảnh báo; **quyết định điều trị luôn do bác sĩ**.

## Màn 7 — Bằng chứng kỹ thuật, 2 phút

- Langfuse: trace một câu hỏi qua 8 node, số token và chi phí mỗi lần gọi (~0,005 USD/tin).
- Một slide số liệu từ `EVALUATION_REPORT.md`:
  - Intent holdout 95,3%
  - Output Guard chặn 60/60 câu xấu, không chặn oan câu nào
  - Chat E2E 30 câu: p50 3,0 giây
  - PolicyChecker holdout recall 0,16: nói thẳng đây là hạn chế và hướng cải thiện

## Câu hỏi hội đồng hay hỏi

- *Bệnh nhân không chịu check-in thì sao?* → Worker quét mất phản hồi: quá 2 ngày không check-in thì mở hồ sơ cho điều dưỡng.
- *Làm sao biết bệnh nhân dùng thuốc đều?* → Bệnh nhân xác nhận ở mỗi lần nhắc thuốc; mỗi liều được ghi một lần (không trùng), và điều dưỡng thấy tỷ lệ tuân thủ 7 ngày. Bình xịt thông minh tự ghi lần xịt là hướng phát triển; trong nghiên cứu, cách này giúp tuân thủ tốt hơn rõ rệt.
- *Sao không dùng BERT để phân loại?* → Dữ liệu nhỏ; LLM nhỏ đạt 95% holdout với chi phí thấp. Xem ADR trong `docs-rebuild/decisions/`.
- *Có app di động không?* → Web responsive. App native/PWA và thông báo đẩy là hướng phát triển; backend là REST nên client nào cũng dùng lại được.
- *AI trả lời sai thì sao?* → Output Guard, trích dẫn bắt buộc, cờ đỏ tất định, và luôn có nhân viên nhận ca.

## Nguồn tham khảo cho trình tự kịch bản

- CDC, Asthma Action Plan: https://www.cdc.gov/asthma/actionplan.html
- American Lung Association, Asthma Action Plan: https://www.lung.org/getmedia/1bb7284c-4b2b-45da-b54d-c24012207957/asthma-action-plan.pdf.pdf
- HealthLinkBC, Asthma zones: https://www.healthlinkbc.ca/healthwise/asthma-zones
- Theo dõi hen từ xa, cảnh báo và chuyển bác sĩ: https://formative.jmir.org/2023/1/e51065/PDF
- Ứng dụng báo triệu chứng hen, nhân viên gọi lại: https://digital.ahrq.gov/ahrq-funded-projects/integrating-patient-reported-outcomes-routine-primary-care-monitoring-asthma
- Bình xịt thông minh và tuân thủ thuốc: https://pmc.ncbi.nlm.nih.gov/articles/PMC10784973
