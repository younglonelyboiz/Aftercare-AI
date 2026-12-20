# Luồng dữ liệu Aftercare AI

Luồng mục tiêu của bản xây lại, tương ứng [DB 18 bảng](DATABASE_DESIGN.md) và [C4](C4Architecture/README.md). Đây là thiết kế, chưa phải mô tả hệ thống đang chạy.

Trọng tâm đồ án là **AI an toàn**: hỏi đáp RAG có trích dẫn, guardrails, trích xuất triệu chứng từ chat, sàng lọc theo quy tắc, Two-Layer Query Cache và Agentic Plan Cache. Phần nghiệp vụ (kế hoạch, nhắc thuốc, hồ sơ xử lý) giữ mức đủ cung cấp ngữ cảnh cho AI và demo đủ 10 use case.

## 1. Vai trò và đầu ra

Bác sĩ phụ trách đợt duyệt kế hoạch; bệnh nhân gửi phiếu, tick thuốc, báo triệu chứng và hỏi đáp; một đội điều dưỡng chung nhận và xử lý hồ sơ; bác sĩ quyết định khi được chuyển. Chatbot trả lời có nguồn, không kê đơn và không tự đóng hồ sơ.

Dữ liệu cần lưu: phiên bản kế hoạch, quan sát bệnh nhân gửi, ghi nhận thuốc, kết quả sàng lọc kèm lý do, hồ sơ xử lý, nhật ký sự kiện, tin nhắn kèm trích dẫn và số liệu AI (intent, cache layer, guard, độ trễ).

## 2. Nhóm dữ liệu

| Nhóm | Bảng | Điểm cần phân biệt |
|---|---|---|
| Định danh và đợt | `users`, `patients`, `care_episodes` | Quyền theo vai trò + quyền bổ sung (`tiep_nhan`, `duyet_nguon`); admin không mặc nhiên đọc hồ sơ. |
| Kế hoạch | `care_plans` (`noi_dung jsonb`) | Nháp khác đã duyệt; một đợt nhiều phiên bản, tối đa một bản đã duyệt. |
| Quan sát và thuốc | `observations`, `medication_logs` | Chưa đo khác `0`; khai bởi bệnh nhân khác AI trích xuất; giờ uống khác giờ ghi nhận. |
| Sàng lọc và xử lý | `screening_results`, `care_cases`, `care_events` | Nguy cơ lâm sàng (quy tắc) khác ưu tiên việc; lưu thành công khác đã có người nhận. |
| AI và tri thức | `chat_*`, `knowledge_*`, `medical_knowledge_chunks`, `query_cache_entries`, `agent_plan_templates`, `ai_summaries` | Có embedding khác đã được duyệt; tóm tắt AI khác quyết định chuyên môn. |
| Thông báo | `notifications` | Đã gửi khác đã đọc. |

## 3. Lập kế hoạch và nhắc thuốc

```mermaid
flowchart LR
    TN["Người có quyền tiep_nhan"] --> DOT[("Giao dịch: đợt nháp + bác sĩ phụ trách + care_events")]
    DOT --> BS["Bác sĩ phụ trách soạn kế hoạch"]
    BS --> NHAP[("care_plans nháp")]
    NHAP --> KT{"noi_dung đạt schema?"}
    KT -->|Chưa| NHAP
    KT -->|Đạt, bác sĩ duyệt| DUYET[("Giao dịch: bản mới da_duyet + bản cũ da_thay_the + đợt dang_theo_doi + care_events")]
    DUYET --> W01["W01 mỗi 5 phút: tính lần nhắc trong 15 phút tới từ kế hoạch đang duyệt và lịch tái khám"]
    W01 --> TB[("notifications, ON CONFLICT DO NOTHING theo khoa_chong_trung")]
    TB --> APP["Bệnh nhân thấy trong ứng dụng"]
    APP --> LOG[("medication_logs theo (med_key, ngày, giờ)")]
```

- Không sinh trước bảng nhiệm vụ. W01 đọc `care_plans.noi_dung.thuoc[].gio` và `theo_doi.gio` của bản `da_duyet`, tạo thông báo với khóa `nhac:{ma_dot}:{med_key}:{ngay}:{gio}`. Chạy lại không tạo trùng.
- Thuốc chỉ được nhắc trong khoảng `tu_ngay`/`den_ngay` của nó (thuốc uống đợt ngắn hết ngày kết thúc thì ngừng nhắc). Ghi liều cho ngày ngoài khoảng này bị API từ chối.
- Nhắc tái khám: W01 đọc `care_episodes.tai_kham_luc` của đợt đang theo dõi, tạo `nhac_tai_kham` lúc trước giờ khám 3 ngày, 1 ngày và 2 giờ, khóa `taikham:{ma_dot}:{tai_kham_luc}:{3d|1d|2h}`. Mốc đã qua lúc đặt lịch thì bỏ.
- Đổi kế hoạch: bản mới thay bản cũ trong một giao dịch; thông báo `CHO_GUI` cũ chuyển `DA_HUY`; nhắc tương lai tự đọc bản mới. Log cũ vẫn trỏ `ma_ke_hoach` cũ nên lịch sử không đổi. `med_key` giữ nguyên qua phiên bản.
- Tick bù: bệnh nhân tick ngày 29/11 cho lần 08:00 ngày 28/11 ghi `ngay_du_kien = 2026-11-28`, `gio_du_kien = 08:00`. Partial unique ngăn tick trùng một lần. Thuốc `khi_can` để trống ngày/giờ.

## 4. Gửi phiếu và báo triệu chứng (form và chat)

```mermaid
flowchart TB
    FORM["Phiếu định kỳ / form triệu chứng"] --> KT["Kiểm tra quyền, schema, khóa chống trùng"]
    CHAT["Lời kể trong chat"] --> TIN[("Lưu chat_messages")]
    TIN --> A12["A12 Intent: bao_trieu_chung?"]
    A12 -->|Câu hỏi, giả định, phủ định| QA["Luồng hỏi đáp (mục 7)"]
    A12 -->|Đang báo| TRICH["A12 trích xuất trường hen bằng LLM (nguon = ai_trich_xuat)"]
    TRICH --> THIEU{"Đủ trường tối thiểu?"}
    THIEU -->|Thiếu| HOI["Hỏi lại bệnh nhân"] --> TIN
    THIEU -->|Đủ| KT
    KT --> LUU[("Giao dịch: observations (+ medication_logs nếu tick kèm)")]
    LUU --> SL["A06 sàng lọc theo rules YAML ngay trong request"]
    SL -->|DO| KHAN["Hướng dẫn khẩn đã duyệt, hiển thị ngay"]
    SL --> GHI[("Giao dịch: screening_results + care_cases nếu cần (khoa_chuyen_ho_tro UK)")]
    GHI -->|Lỗi| W03["W03 quét quan sát chưa có kết quả, chạy bù"]
    W03 --> GHI
```

- `observations.du_lieu` cùng tập trường cho checkin và symptom, nên **form và chat đi chung một bộ quy tắc**. Đây là điểm ghép AI (trích xuất) với an toàn (quy tắc tất định): LLM chỉ điền dữ liệu, quy tắc quyết định `ket_qua`.
- Trường do AI trích xuất ghi `nguon = ai_trich_xuat`; nhân viên thấy rõ khi xem hồ sơ.
- Bệnh nhân báo triệu chứng được cả khi đợt chưa có kế hoạch duyệt (`ma_ke_hoach` NULL); quy tắc cần chỉ số nền thì trả `CHUA_DU_DU_LIEU` cho phần đó.
- Hướng dẫn khẩn không chờ lưu DB, không chờ LLM, không chờ điều dưỡng.
- Chống gửi trùng: `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung`. Mở hồ sơ trùng bị chặn bằng `khoa_chuyen_ho_tro = screen:{ma_sang_loc}`.
- Bổ sung triệu chứng sau khi làm rõ tạo quan sát mới trỏ `ma_ban_truoc`, sàng lọc lại; không ghi đè bản đã sàng lọc. Phiếu mới tốt hơn không tự đóng hồ sơ đang mở.

## 5. Mất phản hồi

W02 chạy mỗi giờ: với mỗi đợt `dang_theo_doi`, tính các ngày phải check-in từ `theo_doi` trong kế hoạch, so với `observations(loai = checkin, ngay_lich)`. Thiếu liên tiếp đủ `nguong_mat_phan_hoi_ngay` thì mở `care_cases(loai_viec = yeu_cau_lien_he, khoa_chuyen_ho_tro = nr:{ma_dot}:{ngay})`. Không suy nguy cơ lâm sàng từ mất liên lạc; thiếu tick thuốc không kích hoạt luồng này.

## 6. Xử lý hồ sơ và bác sĩ đánh giá

```mermaid
flowchart TB
    HS[("care_cases CHO_NHAN")] --> NHAN{"UPDATE ... WHERE nguoi_xu_ly_id IS NULL"}
    NHAN -->|1 người thắng| DD["Điều dưỡng xem tóm tắt AI + dữ liệu gốc, liên hệ, ghi hướng dẫn"]
    DD -->|Trả việc| HS
    DD -->|Cần bác sĩ| CBS["CHO_BAC_SI"]
    CBS --> BS["Bác sĩ phụ trách ghi quyet_dinh_bac_si"]
    BS -->|Đổi điều trị| KH["care_plans phiên bản mới, gắn ma_ke_hoach_moi"]
    BS --> DD
    KH --> DD
    DD -->|Đủ điều kiện| DONG[("HOAN_TAT + ket_qua_dong")]
    DD -.->|Mỗi bước| EV[("care_events")]
```

- Tóm tắt AI (`ai_summaries`) dựng từ quan sát, kết quả sàng lọc, tin nhắn, sự kiện; lưu `source_refs`. Nhân viên kiểm tra trước khi dùng; `noi_dung_da_kiem_tra` tách khỏi `noi_dung_ai`.
- Bác sĩ đánh giá không làm điều dưỡng mất quyền điều phối. Đính chính quyết định ghi đè cột và lưu bản cũ trong `care_events`.

## 7. Hỏi đáp có nguồn và cache hai tầng

```mermaid
flowchart LR
    HOI["Câu hỏi"] --> IG["A12 Input Guard + intent"]
    IG -->|bao_trieu_chung| TC["Luồng mục 4"]
    IG -->|khan_cap| KHAN["Thông điệp khẩn đã duyệt, không gọi LLM"]
    IG -->|ngoai_pham_vi / bị chặn| TU["Từ chối lịch sự"]
    IG -->|Vi phạm chính sách: POL-*| POL["Thông điệp chính sách đã duyệt, BI_CHAN; SELFHARM/MED-STOP mở care_cases"]
    POL --> LUU
    IG -->|ca_nhan_ke_hoach| PC
    IG -->|kien_thuc_chung + whitelist| L1["L1 Redis exact"]
    L1 -->|MISS| L2["L2 pgvector + guard thực thể"]
    L1 -->|HIT| RC["Kiểm tra phien_duyet + Output Guard"]
    L2 -->|HIT| RC
    L2 -->|MISS| PC{"A17 plan cache: có mẫu kế hoạch?"}
    PC -->|HIT: điền slot, kiểm tra allowlist| EXEC["Thực thi các bước qua tool (kiểm tra quyền từng tool)"]
    PC -->|MISS| PLANNER["Planner LLM lập kế hoạch"]
    PLANNER --> EXEC
    EXEC --> RAG["A13 hybrid search + rerank, chỉ đoạn DA_DUYET"]
    RC -->|Không đạt| PC
    RAG --> GEN["A14 gọi LLM"]
    GEN --> OG["A15 Output Guard: bám nguồn, phạm vi, citation"]
    OG -->|Không đạt| FB["Trả lời dự phòng"]
    OG -->|Đạt, kiến thức chung| WB["Write-back L2 + L1"]
    OG -->|Đạt, plan MISS| WBP["Trừu tượng hóa kế hoạch → agent_plan_templates"]
    RC -->|Đạt| LUU
    OG --> LUU[("chat_messages: citations, intent, cache_layer, plan_cache, guard_result, do_tre_ms")]
    FB --> LUU
```

- Câu hỏi cá nhân (về kế hoạch, thuốc của mình) bỏ qua cache câu trả lời (L1/L2) nhưng được dùng **plan cache** ([ADR-002](decisions/ADR-002-AGENTIC-PLAN-CACHING.md)): mẫu kế hoạch chỉ chứa các bước và placeholder, dữ liệu luôn đọc mới qua tool có kiểm tra quyền. Write-back chỉ khi Output Guard đạt và validator xác nhận không còn giá trị cụ thể của bệnh nhân. A13 lấy kế hoạch đang duyệt làm bằng chứng loại `ke_hoach` cùng với đoạn tài liệu.
- Chỉ đoạn có `knowledge_chunk_links` tới tài liệu `DA_DUYET` mới được dùng. Có embedding chưa đồng nghĩa được duyệt.
- Trích dẫn lưu snapshot trong `chat_messages.citations`, nên tài liệu đổi sau này không làm sai câu trả lời cũ.
- Thu hồi tài liệu: giao dịch tăng `phien_duyet` + đặt `vo_hieu_luc` cho các mục L2 phụ thuộc; sau commit xóa key L1. Mỗi hit vẫn kiểm tra `phien_duyet` nên Redis xóa chậm không gây lỗi.
- Cache mặc định tắt đến khi đạt gate trong [ADR-001](decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md).

## 8. Kết thúc, gia hạn và tiếp nhận lại

Bác sĩ phụ trách quyết định. **Gia hạn:** cập nhật `ket_thuc_du_kien` + `care_events(GIA_HAN)`; thuốc có `den_ngay` riêng không tự kéo dài, muốn kéo dài phải duyệt kế hoạch mới. **Kết thúc:** trong một giao dịch, đóng hoặc hủy mọi `care_cases` mở (có `ket_qua_dong`), hủy `notifications` `CHO_GUI`, ghi `care_events(KET_THUC_DOT)`. Hết ngày dự kiến không tự đóng. Kết thúc theo dõi không đồng nghĩa dừng thuốc.

**Lịch tái khám:** bác sĩ phụ trách đặt lịch (lúc xuất viện hoặc sau đó), đổi hoặc hủy lịch có lý do; mỗi thao tác ghi `care_events` (`DAT_LICH_TAI_KHAM` / `HUY_LICH_TAI_KHAM`). Đổi/hủy xóa các nhắc tái khám còn `CHO_GUI`, W01 sinh nhắc theo lịch mới. Hệ thống không ghi nhận bệnh nhân đã đi khám. Sau tái khám nếu cần theo dõi tiếp: đóng đợt cũ, tạo đợt nháp mới `SAU_TAI_KHAM`, bác sĩ duyệt kế hoạch mới (partial unique chỉ cho một đợt chưa kết thúc mỗi bệnh nhân).

## 9. Quan sát và đánh giá AI

- **Langfuse:** A09/A12–A16 gửi trace đã lọc định danh, bất đồng bộ; `ai_trace_id` để tra cứu. Langfuse lỗi không chặn nghiệp vụ.
- **Số liệu trong DB:** `chat_messages.intent`, `cache_layer`, `guard_result`, `do_tre_ms` cho phép báo cáo tỉ lệ hit L1/L2, tỉ lệ hit plan cache, độ trễ theo nhánh, tỉ lệ bị chặn, phân bố intent.
- **Đánh giá offline:** bộ câu hỏi chuẩn (`Data/cache_benchmark_v2/`, `benchmarks/`) chạy qua Langfuse datasets: độ chính xác intent, độ bám nguồn (faithfulness), cache false-hit, plan cache cho kết quả khớp với lập kế hoạch mới, trích xuất triệu chứng đúng trường và đúng trạng thái thiếu dữ liệu.
