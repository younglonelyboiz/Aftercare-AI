# Bàn giao phiên làm việc — Aftercare-AI rebuild

Cập nhật: 03/12/2026. Nhánh: `docs/rebuild-mvp-architecture`. **Chưa commit gì**, người dùng muốn commit dần sau.

## 1. Bối cảnh

- Đồ án sinh viên: theo dõi hen sau xuất viện, dữ liệu mô phỏng. **Trọng tâm là AI** (RAG có trích dẫn, guardrails, trích xuất triệu chứng từ chat, sàng lọc theo quy tắc, cache hai tầng, plan cache). Nghiệp vụ và DB giữ ở mức gọn để dễ kiểm soát.
- Không có bác sĩ duyệt. Ngưỡng lâm sàng phải bám theo hướng dẫn chính thức và ghi trích dẫn; chỗ hướng dẫn không nói rõ thì chọn hướng thận trọng và ghi là giả định.
- Người dùng trao đổi bằng tiếng Việt.

## 2. Đã làm trong phiên trước

| Việc | File |
|---|---|
| DB rút gọn **28 → 18 bảng** (17 mới + `medical_knowledge_chunks` cũ) | [DATABASE_DESIGN.md](DATABASE_DESIGN.md), [DATABASE_DESIGN.dbml](DATABASE_DESIGN.dbml) |
| Luồng dữ liệu viết lại theo 18 bảng | [DATA_FLOW.md](DATA_FLOW.md) |
| C4 C1–C3 cập nhật, thêm **C4 Code** cho pipeline AI | [C4Architecture/](C4Architecture/README.md), [C4-CODE.md](C4Architecture/C4-CODE.md) |
| ADR-002 Agentic Plan Cache (bảng `agent_plan_templates`, component A17, Tool Registry) | [decisions/ADR-002-AGENTIC-PLAN-CACHING.md](decisions/ADR-002-AGENTIC-PLAN-CACHING.md) |
| Cấu trúc backend `src/modules/<module>/` với file phẳng theo layer | [04-BACKEND-STRUCTURE.md](04-BACKEND-STRUCTURE.md) |
| Bộ quy tắc sàng lọc hen (bản đề xuất) + 12 ca kiểm thử | [screening/asthma_v1.yaml](screening/asthma_v1.yaml), [screening/README.md](screening/README.md) |
| Dọn tài liệu cũ: `git rm` file 04/05 cũ trong `docs-rebuild` và 6 tài liệu thiết kế cũ trong `docs/`; đổi `C4Architechture` → `C4Architecture` | — |
| Sửa số bảng và tên bảng trong README gốc, 01/02/03, ADR-001 | — |

### Quyết định đã chốt (không bàn lại)

- 18 bảng: `users`, `patients`, `care_episodes`, `care_plans` (nội dung trong `noi_dung jsonb`), `observations` (gộp checkin và symptom), `medication_logs`, `screening_results`, `care_cases`, `care_events`, `chat_conversations`, `chat_messages` (citations jsonb, `intent`, `cache_layer`, `plan_cache`, `guard_result`, `do_tre_ms`), `knowledge_documents`, `knowledge_chunk_links`, `medical_knowledge_chunks`, `query_cache_entries`, `agent_plan_templates`, `ai_summaries`, `notifications`.
- Bỏ lease, `task_occurrences`, `audit_events`, `clinical_reviews`, `ruleset_versions`. Nhắc thuốc tính lúc chạy từ kế hoạch. Sàng lọc chạy đồng bộ; worker W03 chạy bù.
- Sàng lọc tất định bằng rules YAML có version; LLM (A12) chỉ trích xuất dữ liệu vào `observations.du_lieu`, không quyết định vùng.
- Cache L1 Redis + L2 pgvector (ADR-001) và plan cache (ADR-002) mặc định tắt đến khi đạt gate.
- Backend: `src/core`, `src/modules/{identity,care,observation,screening,cases,notifications,knowledge,cache,assistant}`, `src/workers`. Chỉ `assistant/` có thư mục con.

## 3. ~~Việc đang dở~~ ĐÃ XONG 03/12: asthma_v1.yaml đã cập nhật theo 8 điểm dưới (16 quy tắc, 15 trường, 18 ca kiểm thử trong screening/README.md)

**Cập nhật `screening/asthma_v1.yaml` và `screening/README.md`** theo hướng đã thống nhất. Người dùng đã hỏi về tài liệu Asthma Action Plan trên mạng; cần xác nhận lại với người dùng trước khi sửa, nếu họ chưa đồng ý:

1. Thêm nguồn kế hoạch hành động hen chuẩn: NHLBI và EPA (ba vùng theo PEF: xanh 80–100%, vàng 50–79%, đỏ < 50%; dấu hiệu nguy hiểm: khó đi/khó nói vì khó thở, môi hay móng tím → cấp cứu; thuốc cắt cơn không đỡ → vùng đỏ). Mở PDF gốc để chép đúng câu chữ trước khi trích dẫn:
   - https://internet-prod.nhlbi.nih.gov/sites/default/files/publications/20-HL-8119MonitoringYourAsthma.pdf
   - https://internet-prod.nhlbi.nih.gov/sites/default/files/publications/14-5245.pdf
   - https://epa.gov/system/files/documents/2023-04/Asthma-Action-Plan-2020_rev_508.pdf
2. **PEF đỏ giữ < 60%** theo BYT 1851 và GINA 2023 (trang PDF 41); NHLBI < 50% chỉ ghi để đối chiếu. Mốc 80% thuộc vùng xanh.
3. **SpO₂ theo BYT 1851 Bảng 10** (`Data/page_indexed_byt_1851.md`, trang PDF 45): đỏ < 90%, vàng 90–95%. Nếu giữ 92% thì phải ghi là giả định do sai số máy đo cầm tay.
4. **Thay R15 bằng bộ 4 câu kiểm soát hen của GINA** (BYT 1851, khoảng dòng 426): triệu chứng ban ngày > 2 lần/tuần, thức giấc đêm vì hen, cần cắt cơn > 2 lần/tuần, hạn chế hoạt động. Ghi chú: hướng dẫn tính theo 4 tuần, hệ thống đánh giá từng phiếu.
5. **Bỏ R12 "> 4 nhát/24 giờ"** (không có nguồn), hoặc thay bằng "cắt cơn > 2 lần/tuần".
6. Gắn nguồn NHLBI/EPA cho R02 (tím môi) và R06 (cắt cơn không đỡ), thay `LEGACY`.
7. **Cho phép kế hoạch bệnh nhân ghi đè ngưỡng:** nếu `care_plans.noi_dung` có ngưỡng riêng thì dùng, không có thì dùng mặc định trong YAML. Cập nhật schema `noi_dung` trong DATABASE_DESIGN.md mục 2.1 cho khớp.
8. Đổi `trang_thai` thành căn cứ hướng dẫn BYT/GINA/NHLBI, chưa có bác sĩ thẩm định. Cập nhật lại 12 ca kiểm thử trong README cho khớp ngưỡng mới.

## 4. Lộ trình sau đó

1. **Danh sách intent và whitelist** cho A12/A16/A17: intent (`kien_thuc_chung`, `ca_nhan_ke_hoach`, `bao_trieu_chung`, `khan_cap`, `ngoai_pham_vi`), câu hỏi nào là kiến thức chung, allowlist tool.
2. **Commit** (người dùng sẽ báo khi nào). Đề xuất tách: (a) thiết kế mới, (b) dọn tài liệu cũ, (c) screening. **Không** đưa vào commit: các file benchmark chưa theo dõi (`Data/cache_benchmark*`, `benchmarks/`, `reports/cache/`, `docs-rebuild/cache/`, `docs/superpowers/plans/2026-11-29-cache-benchmark.md`) và thay đổi `.gitignore` có sẵn từ trước.
3. **Dựng khung `backend/src/`** + Alembic 18 bảng + seed dữ liệu mô phỏng.
4. **Lát cắt dọc AI**: Input Guard → RAG trên kho vector cũ → LLM → Output Guard → lưu `chat_messages` kèm citation. Cache và plan cache bật bằng cờ cấu hình.
5. Trích xuất triệu chứng từ chat → `observations` → sàng lọc → `care_cases`.
6. Cache L1/L2 (chạy benchmark sẵn có trong `Data/cache_benchmark_v2`), sau đó plan cache, rồi nghiệp vụ còn lại, rồi `tests/eval/`.

## 5. Lưu ý

- Code cũ trong `backend/app/` (chia theo layer) sẽ được thay bằng `src/`. Vài docstring cũ và file trong `Evidence/W07` còn trỏ tới tài liệu đã xóa; cố ý để nguyên.
- Tài liệu hướng dẫn trong repo: `Data/page_indexed_byt_1851.md`, `Data/page_indexed_gina_2023.md` (có đánh dấu trang PDF).
- Screener cũ để tham khảo: `backend/app/clinical_agents/screener/symptom_screener.py`. Các danh sách từ khóa trong đó dùng làm ca kiểm thử cho A12.

## 6. Bổ sung sau khi viết bàn giao

- **A12 có thêm kiểm tra chính sách**, tách khỏi intent: 7 chính sách `POL-SELFHARM`, `POL-INJECT`, `POL-MED-STOP`, `POL-MED-DOSE`, `POL-RX-NEW`, `POL-DIAG`, `POL-OOS`, kế thừa `backend/app/guardrails/policies/input_policies.yaml`. Vi phạm thì `BI_CHAN`, bỏ qua cache/plan cache/LLM; `POL-SELFHARM` và `POL-MED-STOP` mở `care_cases`. Đã cập nhật C3 (bảng chính sách), C4-CODE (`PolicyHit`), DATA_FLOW mục 7, DATABASE_DESIGN (`guard_result`), 04-BACKEND-STRUCTURE (`policy_checker.py`).
- Bộ red-team cũ (`tests/redteam/`, 171 ca, kết quả trong `docs/BAO_CAO_SAFETY_BENCHMARK.md`) giữ làm regression.
- Việc vặt giao agent khác: [CHORES_FOR_SONNET.md](CHORES_FOR_SONNET.md) (6 việc: gắn nhãn intent, ca phủ định, ca trích xuất, sửa docstring, kiểm link/Mermaid, seed).
