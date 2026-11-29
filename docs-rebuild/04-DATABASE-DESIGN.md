# Thiết kế dữ liệu Aftercare AI cho bản xây lại

> Bản phác thảo trước chuẩn hóa. Để kiểm tra thiết kế hiện tại, đọc [DATABASE_DESIGN.md](DATABASE_DESIGN.md) và [DATA_FLOW.md](DATA_FLOW.md). Các trường và quan hệ có thay đổi sau chuẩn hóa; không dùng bản này làm đặc tả triển khai.

Ngày: 29/11/2026. Trạng thái: bản thiết kế logic để thảo luận, chưa phải schema triển khai.

Bản xây lại bỏ dữ liệu nghiệp vụ cũ và giữ kho vector hiện có theo yêu cầu người dùng. Tài liệu này mô tả thực thể, quan hệ, lịch sử và ràng buộc cần thiết cho 11 use case. Không quyết định vị trí database/schema vật lý, không tạo bảng, không thay đổi DB đang chạy. Các lựa chọn ghi “đề xuất” chưa phải yêu cầu đã duyệt.

## 1. Căn cứ và vấn đề của mô hình cũ

Nguồn yêu cầu: [Scope](01-SCOPE.md), [Features](02-FEATURES.md), [Use cases và BR-01 đến BR-24](03-USE_CASES.md). Yêu cầu mới được ưu tiên khi khác code cũ.

| Đã thấy trong mã nguồn | Hệ quả đối với thiết kế mới | Nguồn |
|---|---|---|
| `auth_users.role` chỉ có admin/nurse/patient; phân công điều dưỡng trực tiếp tới patient_id | Cần bác sĩ, nhóm, ca trực và phân công có thời hạn | [identity.py](../backend/app/models/identity.py) |
| Hồ sơ lấy từ JSON, nhiều patient_id không có FK | Cần thực thể bệnh nhân ổn định, độc lập tài khoản | [patient_context.py](../backend/app/services/patient_context.py) |
| Kế hoạch có ngày bắt đầu/kết thúc và is_active; sửa tạo bản mới nhưng chưa có số phiên bản, người duyệt, đợt riêng | Tách đợt theo dõi khỏi phiên bản kế hoạch | [asthma.py](../backend/app/models/asthma.py), [service](../backend/app/services/asthma_care_service.py) |
| Check-in chỉ gắn patient_id, không gắn đợt hoặc kế hoạch | Không truy chắc được kế hoạch tại thời điểm phiếu được ghi | [asthma.py](../backend/app/models/asthma.py) |
| PEF chuẩn mặc định 500, SpO₂ nền mặc định 98 | Bỏ mặc định chỉ số; lưu thiếu dữ liệu và nguồn xác nhận | [asthma.py](../backend/app/models/asthma.py) |
| Reminder có giờ, trạng thái và lần xác nhận; chưa có thực thể cho từng lần dùng/ngày | Cần nhiệm vụ riêng từng lần và phản hồi riêng để tick bù | [asthma.py](../backend/app/models/asthma.py) |
| Ticket có nhận/đóng nhưng thiếu lịch sử chuyển trách nhiệm, ca và quyết định bác sĩ | Cần hồ sơ xử lý cùng bàn giao được xác nhận | [repository](../backend/app/repositories/asthma_repositories.py) |
| Nhận ticket đọc rồi cập nhật; tự đóng một số ticket theo xác nhận an toàn | Thiết kế nhận độc quyền và không tự đóng từ check-in | [repository](../backend/app/repositories/asthma_repositories.py), [escalation](../backend/app/services/escalation_service.py) |
| Worker dùng ngưỡng 12/24 giờ và tạo ticket theo khoảng thời gian | Không kế thừa ngưỡng như quy tắc đã duyệt; theo lịch check-in và policy phiên bản | [worker](../backend/app/workers/non_response_worker.py) |
| Có audit, outbox, chat và các chunk vector | Giữ ý tưởng truy vết và gửi lại; chỉ giữ dữ liệu vector, thiết kế lại liên kết nghiệp vụ | [audit.py](../backend/app/models/audit.py), [ingest](../pipeline/ingest_to_pgvector.py) |

Repo còn có script nhóm bảng care_plans và asthma_care_plans. Đây là nhận xét về mã nguồn, không phải xác nhận các bảng đang tồn tại trong DB thực tế.

## 2. Cách tổ chức được đề xuất

Có thể mở rộng bảng cũ hoặc dựng mô hình logic mới. Mở rộng bảng cũ giảm thay đổi ban đầu nhưng phải sửa các khái niệm đang trộn lẫn: đợt/kế hoạch, nhiệm vụ/nhắc, cảnh báo/yêu cầu hỗ trợ. Vì không cần dữ liệu nghiệp vụ cũ, bản vẽ này đề xuất mô hình mới, tham khảo các phần hữu ích của code cũ.

Không dùng một bảng lớn chứa mọi thứ trong JSON: quan hệ người bệnh, đợt, trách nhiệm, phiên bản và lịch phải truy vấn và kiểm tra được. JSON chỉ thích hợp cho nội dung form phiên bản hóa, bằng chứng chụp tại thời điểm đánh giá và metadata; không thay FK nghiệp vụ.

Trục chính: **bệnh nhân → đợt theo dõi → phiên bản kế hoạch → mục kế hoạch → nhiệm vụ theo thời điểm → kết quả thực hiện**. Nhánh xử lý nhân viên và nhánh chat/RAG liên kết vào trục này.

Tên tiếng Anh là tên bảng dự kiến, chưa khóa cách đặt tên triển khai. PK là khóa chính, FK là khóa ngoại, UK là duy nhất. Sơ đồ ghi các quan hệ chính; các FK người tạo/duyệt và liên kết phụ được mô tả trong bảng từ điển để tránh sơ đồ quá dày. Dấu `?` trong từ điển nghĩa là tùy chọn.

## 3. Bệnh nhân, nhóm và đợt theo dõi

```mermaid
erDiagram
    USERS |o--o| PATIENTS : account
    USERS ||--o{ TEAM_MEMBERSHIPS : joins
    CARE_TEAMS ||--o{ TEAM_MEMBERSHIPS : members
    CARE_TEAMS ||--o{ SHIFTS : schedules
    SHIFTS ||--o{ SHIFT_MEMBERS : staffs
    TEAM_MEMBERSHIPS ||--o{ SHIFT_MEMBERS : participates
    PATIENTS ||--o{ CARE_EPISODES : has
    CARE_EPISODES ||--o{ EPISODE_TEAM_ASSIGNMENTS : served_by
    CARE_TEAMS ||--o{ EPISODE_TEAM_ASSIGNMENTS : serves
    CARE_EPISODES ||--o{ EPISODE_CLINICIANS : assigned
    USERS ||--o{ EPISODE_CLINICIANS : clinician
    CARE_EPISODES ||--o{ EPISODE_DECISIONS : lifecycle
    EPISODE_DECISIONS ||--o{ EPISODE_CASE_DISPOSITIONS : reconciles
    CARE_CASES ||--o{ EPISODE_CASE_DISPOSITIONS : accounted_for
```

| Bảng | Trường chính dự kiến | Ý nghĩa và ràng buộc |
|---|---|---|
| users | id PK, username UK, role, active, full_name | Bốn role: patient/nurse/doctor/admin. Đề xuất mỗi tài khoản một role trong MVP; không thêm role trưởng ca. Xác thực/session là phần kỹ thuật bổ sung sau. |
| patients | id PK, user_id FK UK ?, patient_code UK, full_name, birth_date?, contact? | Có thể tạo hồ sơ trước khi cấp tài khoản; khi liên kết chỉ liên kết user vai trò patient. Không lưu tuổi cố định. |
| care_teams | id PK, name, active | Nhóm chịu trách nhiệm chăm sóc. |
| team_memberships | id PK, team_id FK, user_id FK, valid_from, valid_to? | Thành viên bác sĩ/điều dưỡng; giữ lịch sử vào/ra nhóm. |
| shifts | id PK, team_id FK, starts_at, ends_at, status | Ca thuộc nhóm. Thời điểm kết thúc phải sau bắt đầu. Người lập/duyệt lịch chưa chốt. |
| shift_members | id PK, shift_id FK, membership_id FK, is_coordinator | UK(shift_id, membership_id); cùng nhóm và thời hạn thành viên bao phủ ca. Ca điều dưỡng đã công bố phải có đúng một điều dưỡng phụ trách. |
| care_episodes | id PK, patient_id FK, discharged_at?, started_at?, expected_end_at?, closed_at?, status | Một lần theo dõi sau xuất viện. Trạng thái đề xuất draft/active/closed. Quá ngày dự kiến không tự closed. |
| episode_team_assignments | id PK, episode_id FK, team_id FK, valid_from, valid_to?, assigned_by FK | Lưu lịch sử nhóm phụ trách. Đề xuất một nhóm chịu trách nhiệm tại một thời điểm, cần xác nhận. |
| episode_clinicians | id PK, episode_id FK, user_id FK, responsibility, valid_from, valid_to? | Phân công bác sĩ/điều dưỡng riêng nếu cần; không tự quyết định mô hình bác sĩ chính/trực. |
| episode_decisions | id PK, episode_id FK, doctor_id FK, kind, old_end_at?, new_end_at?, reason, decided_at | Lịch sử activate/extend/close; kết thúc phải xử lý hoặc chuyển giao việc mở có liên kết đích. |

| episode_case_dispositions | id PK, decision_id FK, case_id FK, disposition, case_event_id FK, destination_case_id FK ? | Khi đóng đợt: ghi từng case cần rà soát đã resolved hoặc chuyển sang case đích có trách nhiệm được nhận. Liên kết case_event chứng minh xử lý; chuyển liên đợt chỉ qua liên kết đích rõ ràng, không đổi episode_id của lịch sử. |

Đề xuất một bệnh nhân có nhiều đợt lịch sử. Giới hạn một đợt active chưa chốt nên chưa coi là ràng buộc bắt buộc. Role chỉ là điều kiện đầu: quyền còn phụ thuộc nhóm, ca, phân công và đợt; admin không mặc nhiên đọc hồ sơ.

## 4. Kế hoạch và từng nhiệm vụ

```mermaid
erDiagram
    CARE_EPISODES ||--o{ PLAN_VERSIONS : versions
    USERS |o--o{ PLAN_VERSIONS : approves
    PLAN_VERSIONS ||--o{ PLAN_ITEMS : contains
    PLAN_ITEMS ||--o| MEDICATION_DETAILS : medication
    PLAN_ITEMS ||--o{ ITEM_SCHEDULES : schedules
    ITEM_SCHEDULES ||--o{ TASK_OCCURRENCES : generates
    TASK_OCCURRENCES ||--o{ MEDICATION_REPORTS : reports
    PLAN_ITEMS ||--o{ MEDICATION_REPORTS : prescribed_item
    TASK_OCCURRENCES ||--o{ CHECKINS : submissions
    TASK_OCCURRENCES ||--o{ NOTIFICATIONS : reminders
    NOTIFICATIONS ||--o{ DELIVERY_ATTEMPTS : attempts
```

| Bảng | Trường chính dự kiến | Ý nghĩa và ràng buộc |
|---|---|---|
| plan_versions | id PK, episode_id FK, version_no, previous_version_id FK ?, status, created_by FK, approved_by FK ?, approved_at?, effective_from?, effective_to?, discharge_summary?, personal_best_pef?, baseline_spo2?, action_plan, change_reason? | UK(episode_id, version_no). Nháp được sửa; nội dung đã duyệt bất biến. Giá trị nền thiếu để null, không tự điền. Lưu nguồn/thời điểm xác nhận các giá trị nền. |
| plan_items | id PK, plan_version_id FK, item_key, type, title, instructions, valid_from?, valid_to?, form_version_id FK ? | Thuốc, check-in, hướng dẫn, tái khám. UK(plan_version_id,item_key); item_key giữ liên hệ cùng mục qua phiên bản, không phải ID của bản cũ. |
| medication_details | plan_item_id PK FK, medicine_name, dose_value?, dose_unit?, dose_text?, route?, use_mode, prn_condition? | Chỉ cho item thuốc. use_mode = scheduled/as_needed. Liều và nội dung bắt buộc cần được duyệt chuyên môn; không tự chuyển thuốc PRN thành lịch cố định. |
| item_schedules | id PK, plan_item_id FK, local_time?, timezone, recurrence, starts_on, ends_on?, window_minutes? | Một mục có nhiều giờ lịch. Định dạng recurrence phải được đặc tả khi triển khai, không dùng chuỗi tự do không kiểm tra. Chỉ lịch được duyệt sinh nhiệm vụ. |
| task_occurrences | id PK, schedule_id FK, logical_occurrence_key, scheduled_at, window_end_at?, status, cancelled_reason?, superseded_by_id FK ? | UK(schedule_id,scheduled_at); tối đa một task không bị hủy cho mỗi logical_occurrence_key trong đợt. Khóa logic giữ định danh cùng lần nhiệm vụ khi thay phiên bản (item_key, ngày và slot lịch ổn định); nếu đổi giờ vẫn là cùng lần thì giữ khóa, nếu thêm lần thực sự thì cấp khóa mới. Mỗi dòng là một lần cụ thể. Kế hoạch và đợt truy qua schedule/item. pending/completed/cancelled; quá hạn tính từ thời gian, không đồng nghĩa bỏ thuốc. |
| medication_reports | id PK, plan_item_id FK, task_id FK ?, patient_id FK, reported_for_at?, taken_at?, recorded_at, source, report_status, supersedes_id FK ?, idempotency_key | Thuốc theo lịch phải gắn task đúng item; PRN không có task. recorded_at là lúc xác nhận, taken_at chỉ có khi bệnh nhân thực sự khai giờ dùng. Không suy ra giờ uống từ giờ nhắc. Một task có tối đa một phản hồi hiện hành; sửa tạo bản kế tiếp. |
| notifications | id PK, recipient_id FK, task_id FK ?, case_id FK ?, type, scheduled_at, status, dedupe_key UK | Thông báo tách khỏi nhiệm vụ; có thể cho task, case hoặc thông báo chung. Lưu payload phiên bản/nội dung đã gửi. |
| delivery_attempts | id PK, notification_id FK, attempted_at, channel, status, provider_ref?, error_code?, delivered_at?, read_at? | Mỗi lần gửi lại là một dòng. Không khẳng định delivered/read khi kênh không có bằng chứng. |

Một task check-in có thể có nhiều phiếu: gửi lại cùng khóa chống trùng trả về phiếu cũ; quan sát mới là phiếu mới. Một task thuốc chỉ có một xác nhận hiện hành dù tick từ form check-in hay thông báo. Check-in không sở hữu bản sao trạng thái thuốc.

Khi đổi kế hoạch: giữ task đã xảy ra và phản hồi; hủy task tương lai bị thay thế, tạo task mới và liên kết thay thế nếu có. Với mục không đổi, phải tránh tạo hai task hoạt động cho cùng lần dùng qua hai phiên bản. Quy tắc ranh giới là thời điểm hiệu lực được bác sĩ xác nhận; không đổi lịch quá khứ. Phiên bản kế hoạch hiệu lực không được chồng lấn trong cùng đợt.

Kế hoạch đã duyệt và tạo lịch hoàn tất là hai trạng thái khác nhau. Đề xuất lưu `schedule_generation_status` và lỗi/lần thử trên plan_versions; retry sinh cùng khóa task, không kích hoạt thông báo của nháp.

## 5. Dữ liệu bệnh nhân và sàng lọc

```mermaid
erDiagram
    CARE_EPISODES ||--o{ CHECKINS : receives
    PLAN_VERSIONS ||--o{ CHECKINS : context
    FORM_VERSIONS ||--o{ CHECKINS : structure
    CARE_EPISODES ||--o{ SYMPTOM_REPORTS : receives
    SYMPTOM_REPORTS ||--o{ SYMPTOM_MESSAGE_LINKS : original_messages
    CHAT_MESSAGES ||--o{ SYMPTOM_MESSAGE_LINKS : source
    CHECKINS |o--o{ SCREENING_ASSESSMENTS : evaluated
    SYMPTOM_REPORTS |o--o{ SCREENING_ASSESSMENTS : evaluated
    RULESET_VERSIONS ||--o{ SCREENING_ASSESSMENTS : rules
    SCREENING_ASSESSMENTS ||--o{ CASE_SOURCES : evidence
    CARE_CASES ||--o{ CASE_SOURCES : sources
```

| Bảng | Trường chính dự kiến | Ý nghĩa và ràng buộc |
|---|---|---|
| form_versions | id PK, code, version_no, definition, approved_by FK ?, approved_at?, status | Nội dung câu hỏi và lựa chọn có phiên bản; người duyệt chưa chốt. Không thay nghĩa câu trả lời cũ khi sửa form. |
| checkins | id PK, episode_id FK, plan_version_id FK, task_id FK ?, form_version_id FK, submitted_by FK, observed_at?, submitted_at, pef_value?, pef_missing_reason?, spo2_value?, spo2_missing_reason?, answers, notes?, idempotency_key | Các FK phải cùng đợt/bệnh nhân. Boolean có trạng thái chưa trả lời; không dùng false thay cho thiếu. Đề xuất cho phiếu bổ sung không gắn task; chính sách cho phép cần chốt. |
| symptom_reports | id PK, episode_id FK, plan_version_id FK, submitted_by FK, channel, onset_at?, reported_at, original_text?, structured_data, extraction_status, idempotency_key | Form và chat cùng thực thể; dữ liệu trích xuất có nguồn và trạng thái chưa rõ, không coi AI đã xác minh. Không hoàn thành task check-in. |
| symptom_message_links | symptom_report_id PK FK, message_id PK FK | Một báo cáo có thể dựa trên nhiều tin nhắn hỏi/đáp; các tin phải đúng bệnh nhân. |
| ruleset_versions | id PK, code, version_no, category, definition, status, approved_by FK ?, approved_at?, effective_from? | category phân biệt clinical_screening và operational_followup. Ngưỡng chuyên môn/thời gian không kế thừa mặc định code cũ. |
| screening_assessments | id PK, checkin_id FK ?, symptom_report_id FK ?, ruleset_version_id FK, assessed_at, result, reasons, input_snapshot, urgent_guidance?, processing_status | Đúng một nguồn check-in hoặc symptom_report. Có insufficient_data khi chưa đủ căn cứ. Lần chạy lại có bản mới; input_snapshot giữ dữ liệu dùng để tính, gồm baseline và phiên bản kế hoạch. |
| case_sources | id PK, case_id FK, assessment_id FK ?, task_id FK ?, appointment_change_id FK ?, message_id FK ?, linked_at, link_reason | Đúng một FK nguồn trên một dòng; nhiều dòng cho nhiều bằng chứng. Nguồn phải cùng đợt/bệnh nhân với case. Mất phản hồi liên kết các task check-in bị lỡ, không phải thiếu tick thuốc. |

Bản ghi phiếu được lưu khác với kết quả sàng lọc thành công và khác với chuyển cảnh báo thành công. Cần lưu trạng thái xử lý/lỗi và retry độc lập; không ghi kết quả bình thường thay cho lỗi sàng lọc. Hướng dẫn khẩn cho người dùng không phụ thuộc nhân viên nhận case.

## 6. Trường hợp cần xử lý, bác sĩ và bàn giao

```mermaid
erDiagram
    CARE_EPISODES ||--o{ CARE_CASES : work
    CARE_CASES ||--o{ CASE_EVENTS : history
    CARE_CASES ||--o{ CLINICAL_REVIEWS : doctor_reviews
    CLINICAL_REVIEWS ||--o{ FOLLOWUP_ACTIONS : next_steps
    CARE_CASES ||--o{ CASE_ASSIGNMENTS : responsibility
    USERS ||--o{ CASE_ASSIGNMENTS : owns
    SHIFTS ||--o{ HANDOVERS : outgoing
    HANDOVERS ||--|{ HANDOVER_ITEMS : items
    CARE_CASES |o--o{ HANDOVER_ITEMS : work_item
    CARE_EPISODES ||--o{ HANDOVER_ITEMS : patient_context
    HANDOVER_ITEMS |o--o| CASE_ASSIGNMENTS : accepted_transfer
```

| Bảng | Trường chính dự kiến | Ý nghĩa và ràng buộc |
|---|---|---|
| care_cases | id PK, episode_id FK, team_id FK, kind, priority, clinical_risk?, status, opened_at, first_response_due_at?, resolved_at?, resolution?, policy_version_id FK ?, row_version | kind = clinical_alert/non_response_contact/appointment_support. Priority công việc khác clinical_risk; mất liên lạc không tự có mức nguy cơ lâm sàng. Status đề xuất unclaimed/in_progress/waiting_doctor/resolved. |
| case_events | id PK, case_id FK, actor_id FK ?, event_type, occurred_at, reason, content, previous_state?, new_state?, related_case_id FK ? | Liên hệ, không liên hệ được, đổi mức ưu tiên, chuyển, đóng/mở lại, hợp nhất. Chỉ thêm; không ghi đè lý do cảnh báo trước bằng dữ liệu mới. Chuyển case cần ID đích. |
| case_assignments | id PK, case_id FK, user_id FK, responsibility, assigned_at, accepted_at?, ended_at?, created_by_handover_item_id FK UK ? | responsibility = coordination/medical_review. Tối đa một người đang nhận cho từng loại trách nhiệm trên case. Điều dưỡng vẫn điều phối khi chờ bác sĩ. |
| clinical_reviews | id PK, case_id FK, doctor_id FK, requested_at, accepted_at?, decided_at?, status, decision?, rationale?, resulting_plan_version_id FK ? | Phân biệt yêu cầu, nhận, quyết định. Mỗi quyết định có bác sĩ và lý do; sửa quyết định đã ký tạo phiên bản/ghi nhận bổ sung có liên kết. |
| followup_actions | id PK, review_id FK, assigned_to FK ?, accepted_by FK ?, responsible_team_id FK, instruction, due_at?, status, acknowledged_at?, completed_at?, completion_evidence? | Việc sau quyết định: bổ sung dữ liệu, liên hệ, theo dõi đi khám. Gửi chỉ dẫn chưa phải hoàn thành; kết quả thực hiện phải có bằng chứng/nguồn. assigned_to là người được giao; khi nhận/đang xử lý phải có accepted_by và acknowledged_at. Bàn giao case phải chuyển hoặc xác nhận rõ người tiếp tục từng action chưa xong; không để assigned_to cũ mất quyền mà action vẫn treo. |
| handovers | id PK, from_shift_id FK, to_shift_id FK, created_by FK, created_at, status | Gói bàn giao giữa ca, không làm thay đổi trạng thái case hoặc thời gian chờ. |
| handover_items | id PK, handover_id FK, episode_id FK, case_id FK ?, responsibility?, from_assignment_id FK ?, from_user_id FK ?, proposed_to_user_id FK ?, summary_id FK ?, next_step, reviewed_by FK, sent_at?, accepted_by FK ?, accepted_at?, status | Có thể bàn giao case hoặc bệnh nhân cần chú ý không có case. Từng mục nhận riêng; case/episode phải khớp. Mỗi mục chỉ chuyển một loại responsibility. Với case: xác nhận tạo assignment mới, kết thúc assignment cũ trong cùng giao dịch. |

Người nhận phải thuộc phạm vi hợp lệ và trách nhiệm tương ứng. Mục bàn giao case lưu thêm `from_assignment_id` để xác định chính xác trách nhiệm nguồn; khi nhận phải kiểm tra assignment này vẫn hiện hành, tránh nhận một bản bàn giao cũ sau khi case đã chuyển người. Với mục chỉ theo dõi bệnh nhân, việc xác nhận ghi người tiếp nhận chú ý, không tự tạo case hoặc cấp quyền ngoài phân công. Bàn giao đã gửi nhưng chưa nhận không xóa người đang chịu trách nhiệm. Nếu hết ca mà chưa ai nhận, hiển thị người phụ trách để điều phối; quyền xử lý của người giao sau ca còn cần chốt. Công việc theo dõi sau quyết định đi cùng case, không mất khi bàn giao.

Nhận đồng thời cần thao tác nguyên tử: chỉ một người nhận thành công. Dùng row_version để phát hiện sửa dựa trên dữ liệu cũ. Không mô hình hóa “quá hạn” thành trạng thái thay thế waiting_doctor: lưu hạn và tính quá hạn song song. Đổi ưu tiên có thể điều chỉnh hạn theo policy và ghi lịch sử; bàn giao không tự đặt lại hạn.

Không tự hợp nhất chỉ vì cùng bệnh nhân trong vài phút. case_sources giữ mọi nguồn; tiêu chí cùng vấn đề là điểm mở. Chống gửi trùng kỹ thuật và hợp nhất hai báo cáo nghiệp vụ là hai việc khác nhau.

## 7. Tái khám và đổi lịch

```mermaid
erDiagram
    CARE_EPISODES ||--o{ FOLLOWUP_APPOINTMENTS : follows
    PLAN_ITEMS ||--o{ FOLLOWUP_APPOINTMENTS : originates
    FOLLOWUP_APPOINTMENTS ||--o{ APPOINTMENT_REVISIONS : history
    FOLLOWUP_APPOINTMENTS ||--o{ APPOINTMENT_CHANGE_REQUESTS : requests
    FOLLOWUP_APPOINTMENTS ||--o{ ATTENDANCE_REPORTS : patient_reports
    APPOINTMENT_REVISIONS ||--o{ ATTENDANCE_REPORTS : refers_to
```

| Bảng | Trường chính dự kiến | Ý nghĩa và ràng buộc |
|---|---|---|
| followup_appointments | id PK, episode_id FK, origin_plan_item_id FK, current_revision_id FK ? | Một cuộc tái khám dự kiến, không phải hệ thống đặt chỗ khám. Item phải thuộc cùng đợt. |
| appointment_revisions | id PK, appointment_id FK, version_no, scheduled_at?, location?, instructions, status, confirmed_by FK ?, confirmed_at? | Có thể chưa có giờ cụ thể và chỉ có hướng dẫn đặt lịch. UK(appointment_id,version_no). current_revision_id phải thuộc đúng appointment và đã được xác nhận. |
| appointment_change_requests | id PK, appointment_id FK, requested_by FK, requested_at, reason, preferred_time?, status, resulting_revision_id FK ? | Khi chờ đổi giữ revision hiện hành. Yêu cầu nối case hỗ trợ qua case_sources. Lịch mới chỉ thay sau xác nhận. |
| attendance_reports | id PK, appointment_id FK, revision_id FK, patient_id FK, attended_at?, reported_at, report, source, supersedes_id FK ? | Phân biệt ngày khám và lúc báo; nguồn patient_reported. Không mặc định chưa báo là bỏ khám. |

Thông báo tái khám cần FK `appointment_revision_id` trên notifications để biết đã nhắc lịch nào; khi lịch đổi, hủy nhắc tương lai của revision cũ. Không duy trì song song hai lịch có thể sửa độc lập trong item_schedules và appointment_revisions: lịch tái khám thực tế lấy từ revision được xác nhận, item chỉ giữ nguồn yêu cầu của bác sĩ.

## 8. Hội thoại, nguồn tri thức và audit

```mermaid
erDiagram
    PATIENTS ||--o{ CHAT_CONVERSATIONS : owns
    CHAT_CONVERSATIONS ||--o{ CHAT_MESSAGES : messages
    CHAT_MESSAGES ||--o{ MESSAGE_CITATIONS : cites
    PLAN_VERSIONS |o--o{ MESSAGE_CITATIONS : personal_plan
    KNOWLEDGE_RELEASES |o--o{ MESSAGE_CITATIONS : document_release
    KNOWLEDGE_RELEASES ||--o{ KNOWLEDGE_CHUNK_LINKS : indexes
    MEDICAL_KNOWLEDGE_CHUNKS ||--o{ KNOWLEDGE_CHUNK_LINKS : retained_vector
    CHAT_MESSAGES ||--o{ AI_SUMMARY_SOURCES : source
    AI_SUMMARIES ||--o{ AI_SUMMARY_SOURCES : provenance
    CARE_EPISODES ||--o{ AI_SUMMARIES : summarizes
```

| Bảng | Trường chính dự kiến | Ý nghĩa và ràng buộc |
|---|---|---|
| chat_conversations | id PK, patient_id FK, owner_user_id FK, created_at, title | Một người bệnh, không trộn bộ nhớ giữa người dùng. |
| chat_messages | id PK, conversation_id FK, sequence, role, content, created_at, episode_id FK ?, plan_version_id FK ?, safety_status | UK(conversation_id,sequence); đóng băng ngữ cảnh theo từng tin/lượt, không chỉ gắn một kế hoạch vào toàn hội thoại. Chính sách chat sau đóng đợt chưa chốt. |
| message_citations | id PK, message_id FK, source_kind, plan_version_id FK ?, knowledge_release_id FK ?, chunk_id?, quoted_snapshot, page?, content_hash | Đúng một loại nguồn kế hoạch hoặc tài liệu. Với tài liệu, (release_id,chunk_id) phải tồn tại trong knowledge_chunk_links. Giữ nội dung/hash tại lúc trả lời để truy vết khi nguồn thay đổi. |
| knowledge_releases | id PK, document_key, version_label, source_uri?, content_hash?, status, approved_by FK ?, approved_at? | Lớp metadata mới quản lý tài liệu được duyệt; không tự coi tài liệu cũ là đã duyệt. Người có quyền duyệt còn mở. |
| knowledge_chunk_links | release_id PK FK, chunk_id PK, indexed_content_hash | Liên kết release tới chunk cũ bằng chunk_id duy nhất. Nếu cùng DB có thể FK; khác DB thì tham chiếu logic và kiểm tra tồn tại/hash. |
| medical_knowledge_chunks | giữ nguyên hiện có | Gồm chunk_id, content, embedding vector(1024), document/page/citation/metadata theo script hiện tại. Không tái tạo, đổi chiều vector hoặc nạp đè trong đợt thiết kế. |
| ai_summaries | id PK, episode_id FK, case_id FK ?, purpose, content, generated_at, reviewed_by FK ?, reviewed_at?, reviewed_content? | Tóm tắt không phải kết luận chuyên môn; giữ bản AI và bản nhân viên kiểm tra. |
| ai_summary_sources | id PK, summary_id FK, message_id FK ?, checkin_id FK ?, symptom_report_id FK ?, case_event_id FK ?, clinical_review_id FK ?, plan_version_id FK ? | Đúng một nguồn mỗi dòng, nhiều dòng mỗi tóm tắt; nguồn cùng bệnh nhân. Có thể bổ sung FK task/medication_report/attendance_report khi tóm tắt dùng các dữ liệu đó. |
| audit_events | id PK, actor_id FK ?, actor_kind, action, resource_type, resource_id, occurred_at, reason?, trace_id, change_summary | Nhật ký toàn hệ thống, kể cả tác nhân system. Tham chiếu resource đa loại là ngoại lệ có chủ đích, không thay các FK nghiệp vụ. Chính sách bất biến và quyền đọc cần cưỡng chế khi triển khai. |
| outbox_events | id PK, event_key UK, aggregate_type, aggregate_id, payload, created_at, status, attempts, last_error? | Lưu yêu cầu xử lý/gửi cùng giao dịch với thay đổi nghiệp vụ. Consumer chống trùng. Khác delivery_attempts là kết quả gửi thực tế từng lần. |

Kho vector được giữ nguyên dữ liệu. Trước triển khai cần đọc catalog thực tế để xác nhận tên bảng/schema, khóa và cấu trúc, vì hiện tại mới đối chiếu script. Bổ sung metadata duyệt nguồn không đòi hỏi tính lại embedding. Khi cập nhật tri thức về sau, không ghi đè âm thầm chunk đang được citation tham chiếu; tạo release mới và kiểm tra hash.

Auth sessions, hạn chế đăng nhập, bộ nhớ hội thoại tối ưu và log chi tiết agent là phần kỹ thuật đặc tả sau. Không cần chuyển dữ liệu cũ của các bảng này. Nội dung chat gốc và nguồn tóm tắt được giữ trong mô hình mới; không dùng tóm tắt AI làm nguồn sự thật duy nhất.

## 9. Các ràng buộc xuyên suốt

1. Mọi liên kết con phải đúng bệnh nhân và đợt; task → schedule → item → version phải khớp ngữ cảnh phiếu, medication_report.item phải chính là item của task, clinical_review.resulting_plan_version phải thuộc đợt của case; chỉ FK riêng từng ID chưa đủ ngăn nối nhầm hai đợt. Thiết kế vật lý cần khóa ghép hoặc kiểm tra giao dịch phù hợp.
2. Dữ liệu đã duyệt/đã ghi nhận được giữ lịch sử. Không cascade xóa tài khoản, kế hoạch hoặc ca dẫn tới mất dữ liệu chăm sóc; vô hiệu hóa/đóng thay vì xóa theo quy trình thường ngày. Chính sách lưu giữ/xóa dữ liệu chưa chốt.
3. Lưu thời điểm có múi giờ, quy về UTC; lịch lặp giữ timezone Asia/Ho_Chi_Minh và giờ địa phương. Phân biệt scheduled_at, observed/taken_at, recorded/submitted_at, sent_at, accepted_at và completed_at.
4. Khóa chống gửi trùng có phạm vi người gửi + loại thao tác + idempotency_key, kèm hash yêu cầu; cùng khóa khác nội dung phải báo xung đột. Sinh task và notification có khóa nghiệp vụ riêng.
5. Tạo phản hồi và cập nhật task phải nhất quán; bản sửa phản hồi liên kết bản trước và phải thuộc cùng task/item/bệnh nhân, không tạo hai nhánh hiện hành; tạo case và yêu cầu chuyển/gửi phải nhất quán qua outbox. Lưu DB thành công không được hiển thị như đã gửi/đã nhận.
6. Sửa kế hoạch đồng thời phải phát hiện phiên bản cũ, duyệt và đổi phiên bản hiệu lực phải nguyên tử. Có thể có nhiều nháp nhưng không có hai bản hiệu lực chồng lấn cho cùng đợt.
7. Nhận case và nhận bàn giao phải nguyên tử, kiểm tra quyền tại thời điểm nhận. FK user không tự chứng minh user là bác sĩ hoặc còn được phân công.
8. Thiếu số đo, không có thiết bị, chưa trả lời, phủ định triệu chứng và chỉ số bình thường là các trạng thái khác nhau. Giá trị thiếu có lý do khi người dùng cung cấp; không ép người dùng bịa lý do.
9. Sự kiện chỉ thêm và snapshot có mục đích truy vết; không sao chép toàn bộ hồ sơ vào mọi log. Phạm vi PHI, thời gian lưu và quyền đọc phải đặc tả trước dữ liệu thật.
10. Không tự đóng đợt/case vì hết ngày, tick thuốc hay check-in tốt hơn. Không liên hệ được là kết quả liên hệ, không mặc nhiên là kết quả hoàn tất case.

## 10. Đối chiếu 11 use case

| Use case | Thực thể chính | Điều phải kiểm chứng khi triển khai |
|---|---|---|
| UC-CP-01 | care_episodes, plan_versions, plan_items, item_schedules, task_occurrences | Nháp không sinh nhắc; bác sĩ duyệt; retry tạo lịch không trùng; lịch sử không đổi. |
| UC-CI-01 | checkins, form_versions, screening_assessments, case_sources | Không giả định chỉ số; gửi lại không trùng; báo rõ lỗi sàng lọc/chuyển. |
| UC-RM-01 | medication_details, task_occurrences, medication_reports, notifications | Tick bù đúng lần/ngày; từ hai giao diện vẫn một phản hồi hiện hành; PRN không sinh lịch cố định. |
| UC-NR-01 | task_occurrences, notifications, delivery_attempts, care_cases, ruleset_versions | Dựa lịch check-in và policy; mất phản hồi là yêu cầu liên hệ; không suy từ thiếu tick thuốc. |
| UC-SY-01 | symptom_reports, symptom_message_links, screening_assessments | Form/chat chung báo cáo; giữ lời gốc; không tự hoàn thành check-in. |
| UC-QA-01 | chat_messages, message_citations, knowledge_releases, plan_versions | Đúng bệnh nhân/kế hoạch tại lượt chat; nguồn truy vết; thiếu căn cứ có trạng thái rõ. |
| UC-AL-01 | care_cases, case_sources, case_assignments, case_events | Một người nhận; có bằng chứng nguồn và lịch sử; đóng có lý do và quyền. |
| UC-DR-01 | clinical_reviews, followup_actions, plan_versions | Quyết định có bác sĩ; việc tiếp theo có trách nhiệm; gửi chưa phải thực hiện. |
| UC-FU-01 | followup_appointments, appointment_revisions, appointment_change_requests, attendance_reports | Chưa xác nhận không phải bỏ khám; đổi lịch chờ duyệt không xóa lịch cũ. |
| UC-SH-01 | shifts, handovers, handover_items, case_assignments, ai_summaries | Từng mục xác nhận; chuyển trách nhiệm nguyên tử; không reset thời gian chờ. |
| UC-EP-01 | episode_decisions, care_episodes, task_occurrences, case_events | Bác sĩ kết thúc/gia hạn; việc mở xử lý/chuyển đích rõ; không tự ngừng thuốc. |

## 11. Tình huống dùng để kiểm tra bản vẽ

- **Tick bù:** task thuốc sáng 28/11 → report ghi nhận ngày 29/11 → không tạo task thuốc mới, không thay taken_at bằng giờ tick nếu chưa khai.
- **Đổi kế hoạch:** bản 1 đã có phiếu → bản 2 hiệu lực từ thời điểm bác sĩ duyệt → phiếu vẫn về bản 1, task tương lai thay theo bản 2.
- **Hai điều dưỡng cùng nhận:** cùng đọc case unclaimed → chỉ một giao dịch tạo assignment đang hiệu lực thành công, người còn lại nhận xung đột.
- **Giao ca khi chờ bác sĩ:** case giữ waiting_doctor, hạn giữ nguyên → người nhận xác nhận mục bàn giao → trách nhiệm điều phối chuyển; yêu cầu bác sĩ và việc tiếp theo không mất.
- **Báo khó chịu qua nhiều tin:** một symptom_report liên kết nhiều message → một assessment → gắn vào case phù hợp theo tiêu chí hợp nhất được chốt sau.
- **Mất phản hồi nhưng gửi nhắc lỗi:** task chưa hoàn thành và attempt failed được lưu riêng → không suy diễn bỏ thuốc hay nguy cơ lâm sàng; xử lý theo policy liên hệ được duyệt.
- **Đổi lịch chưa xác nhận:** request pending → revision cũ còn hiện hành → sau xác nhận mới chuyển current_revision và nhắc tương lai.
- **Đến ngày cuối:** episode vẫn active → bác sĩ xem việc mở rồi ghi close/extend → không tự tuyên bố ngừng thuốc.
- **Tóm tắt bị sửa:** giữ nội dung AI, nguồn gốc và nội dung đã kiểm tra; không thay dữ liệu check-in hoặc quyết định bác sĩ.

## 12. Những quyết định còn mở

| Điểm cần chốt | Ảnh hưởng thiết kế hoặc hành vi |
|---|---|
| Một hay nhiều đợt active; một hay nhiều nhóm phụ trách đồng thời | Ràng buộc duy nhất theo thời gian và cách xác định đợt khi chat. |
| Bác sĩ chính/trực, phân công điều dưỡng, quyền đóng từng mức | Quy tắc truy cập và trách nhiệm medical_review/coordination. |
| Người lập/duyệt lịch trực; thiếu người và bàn giao chưa nhận | Quyền lịch trực, đường xử lý quá hạn, quyền sau hết ca. |
| Ngưỡng mất phản hồi, thời hạn xử lý, số lần nhắc, kênh gửi | Nội dung ruleset_versions; không tự chốt bằng ngưỡng code cũ. |
| Tuổi tham gia, nội dung form và ngưỡng chuyên môn | form_versions, điều kiện kích hoạt kế hoạch và screening. |
| Tiêu chí cùng vấn đề; báo cáo sau case resolved | Liên kết case_sources, tạo case mới hoặc mở lại có lịch sử. |
| Sau ngày dự kiến nhưng chưa kết thúc; sau khi đóng, tái nhập viện/ngừng tham gia | Sinh task, nhận báo cáo, phạm vi chat và trạng thái đợt bổ sung nếu cần. |
| Người duyệt tài liệu/rule và xử lý tài liệu thu hồi | Quyền knowledge_releases/ruleset_versions; lọc nguồn dùng cho RAG. |
| Cho phiếu check-in bổ sung ngoài lịch; sửa phản hồi thuốc | task_id tùy chọn, chuỗi supersedes và quy tắc phản hồi hiện hành. |

Các điểm này không ngăn đọc và thảo luận ERD, nhưng phải chốt trước khi coi bản thiết kế là đặc tả triển khai. Không cần quyết định database riêng hay schema riêng ở bước này.
