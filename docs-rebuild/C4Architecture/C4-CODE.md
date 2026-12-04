# C4 — Code: pipeline AI

[Danh mục C4](README.md) · [C3](C3-COMPONENT.md)

**Phạm vi:** chỉ phóng to pipeline AI trong container API (A09, A10, A12–A17, Tool Registry), là trọng tâm đồ án. Phần nghiệp vụ (đợt, kế hoạch, hồ sơ) đơn giản nên không vẽ mức Code. Tên lớp và chữ ký hàm là **thiết kế mục tiêu**, chưa có trong code; khi triển khai, ưu tiên code và cập nhật lại sơ đồ này.

Quy ước: `<<interface>>` là `typing.Protocol` của Python; `<<value>>` là dataclass/Pydantic model bất biến. Mũi tên nét liền là phụ thuộc lúc chạy; mũi tên tam giác rỗng là hiện thực interface.

## 1. Sơ đồ lớp

```mermaid
classDiagram
    direction LR

    class ChatOrchestrator {
        <<A09>>
        +handle(turn: ChatTurn, ctx: AuthContext) ChatReply
        -answer_knowledge(...)
        -answer_personal(...)
        -fallback(reason) ChatReply
    }

    class InputGuard {
        <<A12>>
        +classify(text, ctx) IntentResult
        +extract_symptoms(text, ctx) SymptomExtraction
    }

    class QueryCache {
        <<A16>>
        +lookup(q: NormalizedQuery) CacheHit?
        +write(q, answer, snapshot)
        +invalidate_document(ma_tai_lieu)
    }
    class CacheLayer {
        <<interface>>
        +get(q) CacheCandidate?
        +put(entry)
    }
    class RedisExactCache {
        <<L1>>
    }
    class PgSemanticCache {
        <<L2>>
        -entity_guard
        -nli_checker
    }

    class PlanCache {
        <<A17>>
        +match(intent, keywords) PlanTemplate?
        +bind(template, ctx, text) ExecutionPlan?
        +store_from_trace(trace: ExecutionTrace)
        +record_outcome(template_id, success)
    }
    class PlanTemplateValidator {
        +validate(template) void
    }

    class Planner {
        +plan(text, ctx, tools: ToolSpec[]) ExecutionPlan
    }
    class PlanExecutor {
        +execute(plan, ctx) ExecutionTrace
    }
    class ToolRegistry {
        +get(name) Tool
        +specs() ToolSpec[]
    }
    class Tool {
        <<interface>>
        +name: str
        +args_schema: type
        +run(args, ctx: AuthContext) ToolResult
    }
    class GetActivePlanTool
    class GetMedicationLogsTool
    class SearchKnowledgeTool

    class Retriever {
        <<A13>>
        +search(query, ctx) Evidence[]
    }
    class KnowledgeRegistry {
        <<A10>>
        +approved_chunk_ids() set
        +is_snapshot_valid(snapshot) bool
    }
    class ModelGateway {
        <<A14>>
        +generate(prompt, opts) Generation
    }
    class OutputGuard {
        <<A15>>
        +check(answer, evidence) GuardResult
    }
    class ChatRepository {
        +save_turn(turn, reply)
    }
    class Tracer {
        <<Langfuse adapter>>
        +span(name) Span
    }

    ChatOrchestrator --> InputGuard
    ChatOrchestrator --> QueryCache
    ChatOrchestrator --> PlanCache
    ChatOrchestrator --> Planner
    ChatOrchestrator --> PlanExecutor
    ChatOrchestrator --> ModelGateway
    ChatOrchestrator --> OutputGuard
    ChatOrchestrator --> ChatRepository
    ChatOrchestrator --> Tracer

    InputGuard --> ModelGateway
    QueryCache --> CacheLayer
    CacheLayer <|.. RedisExactCache
    CacheLayer <|.. PgSemanticCache
    QueryCache --> KnowledgeRegistry
    QueryCache --> OutputGuard

    PlanCache --> PlanTemplateValidator
    PlanCache --> ModelGateway : điền slot khó
    Planner --> ModelGateway
    Planner --> ToolRegistry
    PlanExecutor --> ToolRegistry
    ToolRegistry --> Tool
    Tool <|.. GetActivePlanTool
    Tool <|.. GetMedicationLogsTool
    Tool <|.. SearchKnowledgeTool
    SearchKnowledgeTool --> Retriever
    Retriever --> KnowledgeRegistry
```

### Đối tượng giá trị

```mermaid
classDiagram
    direction LR
    class AuthContext {
        <<value>>
        user_id
        role
        patient_id?
        ma_dot?
    }
    class IntentResult {
        <<value>>
        intent
        policy_hits: PolicyHit[]
        task_keywords: str[]
        is_emergency: bool
        safety_status
        personal_ref: bool
    }
    class PolicyHit {
        <<value>>
        rule_id
        action: BLOCK
        mo_ho_so: bool
        uu_tien?
    }
    class ExecutionPlan {
        <<value>>
        steps: PlanStep[]
        source: CACHE|PLANNER
        template_id?
    }
    class PlanStep {
        <<value>>
        tool: str
        args: dict
    }
    class PlanTemplate {
        <<value>>
        id
        steps: PlanStep[]  placeholder only
        slots: dict
        versions
    }
    class ExecutionTrace {
        <<value>>
        plan
        results: ToolResult[]
        evidence: Evidence[]
    }
    class Evidence {
        <<value>>
        kind: tai_lieu|ke_hoach
        ref_id
        text
        hash
    }
    class ChatReply {
        <<value>>
        text
        citations: Citation[]
        intent
        cache_layer
        plan_cache
        guard_result
        latency_ms
    }
    IntentResult *-- PolicyHit
    ExecutionPlan *-- PlanStep
    PlanTemplate *-- PlanStep
    ExecutionTrace *-- ExecutionPlan
    ExecutionTrace *-- Evidence
```

`ChatReply` ánh xạ 1-1 vào các cột `chat_messages` (`citations`, `intent`, `cache_layer`, `plan_cache`, `guard_result`, `do_tre_ms`).

## 2. Interface chính

```python
class Tool(Protocol):
    name: str
    args_schema: type[BaseModel]
    def run(self, args: BaseModel, ctx: AuthContext) -> ToolResult: ...
    # Mỗi tool tự gọi A02 kiểm tra quyền theo ctx; không tin tham số từ template/LLM.

class CacheLayer(Protocol):
    def get(self, q: NormalizedQuery) -> CacheCandidate | None: ...
    def put(self, entry: CacheEntry) -> None: ...
    # Lỗi hạ tầng -> trả None (MISS), không raise ra orchestrator.

class PlanCache(Protocol):
    def match(self, intent: str, keywords: list[str]) -> PlanTemplate | None: ...
    def bind(self, t: PlanTemplate, ctx: AuthContext, text: str) -> ExecutionPlan | None: ...
    def store_from_trace(self, trace: ExecutionTrace) -> None: ...
    # bind trả None nếu slot không điền được hoặc tool ngoài allowlist -> coi là MISS.
    # store_from_trace gọi PlanTemplateValidator; còn literal dữ liệu bệnh nhân thì bỏ qua, không lưu.
```

## 3. Sequence: một lượt hỏi đáp

```mermaid
sequenceDiagram
    autonumber
    participant O as ChatOrchestrator
    participant IG as InputGuard
    participant QC as QueryCache
    participant PC as PlanCache
    participant PL as Planner
    participant EX as PlanExecutor
    participant T as Tool(s)
    participant MG as ModelGateway
    participant OG as OutputGuard
    participant R as ChatRepository

    O->>IG: classify(text, ctx)
    IG-->>O: IntentResult
    alt khan_cap
        O->>R: save_turn(thông điệp khẩn đã duyệt)
    else policy_hits có BLOCK
        O->>R: save_turn(thông điệp chính sách, trang_thai_an_toan=BI_CHAN)
        Note over O: POL-SELFHARM / POL-MED-STOP: mở care_cases qua A07
    else bao_trieu_chung
        O->>IG: extract_symptoms -> A04/A06 (luồng sàng lọc)
    else kien_thuc_chung
        O->>QC: lookup(q)
        alt hit hợp lệ (phien_duyet + OutputGuard đạt)
            QC-->>O: CacheHit
            O->>R: save_turn(cache_layer=L1/L2)
        else miss
            Note over O: chuyển xuống nhánh plan như câu cá nhân
        end
    end
    opt kien_thuc_chung MISS hoặc ca_nhan_ke_hoach
        O->>PC: match(intent, keywords)
        alt template có và bind thành công
            PC-->>O: ExecutionPlan(source=CACHE)
        else
            O->>PL: plan(text, ctx, tool specs)
            PL->>MG: generate(planner prompt)
            PL-->>O: ExecutionPlan(source=PLANNER)
        end
        O->>EX: execute(plan, ctx)
        EX->>T: run(args, ctx) từng bước, kiểm tra quyền
        EX-->>O: ExecutionTrace(evidence)
        O->>MG: generate(answer prompt + evidence)
        O->>OG: check(answer, evidence)
        alt đạt
            opt plan từ PLANNER
                O->>PC: store_from_trace(trace)
            end
            opt kien_thuc_chung
                O->>QC: write(...)
            end
        else không đạt
            O->>O: fallback()
        end
        O->>PC: record_outcome(template_id, đạt?)
        O->>R: save_turn(citations, plan_cache, guard_result, latency)
    end
```

Sơ đồ trên là thiết kế đầy đủ. **Bản v1** chưa dùng planner LLM và plan cache (`PC`, `PL`): bước chọn tool theo luật cố định trong node `retrieve`; plan cache là hướng phát triển.

Ánh xạ sang đồ thị LangGraph v1 (8 node, xem [04-BACKEND-STRUCTURE](../04-BACKEND-STRUCTURE.md)):
các nhánh khẩn cấp, chính sách và `fallback()` đều là node `canned_reply` (chỉ dùng thông điệp đã duyệt, không gọi LLM).
Bước `store_from_trace` / `QC.write`, `record_outcome` và `save_turn` nằm trong node `finalize`.
Chọn tool + `execute` là node `retrieve`. Khi bật plan cache ở bản sau, `PC.match` sẽ là node `plan_cache_match`, tách khỏi `plan` để đo HIT/MISS.

## 4. Quy tắc lỗi

| Lỗi | Xử lý |
|---|---|
| `input_policies.yaml` không nạp được | Không phục vụ chat tự do (fail-closed); vẫn cho gửi form triệu chứng |
| Redis/L2 lỗi | `CacheLayer.get` trả `None` → MISS |
| `KnowledgeRegistry` không xác minh được snapshot | Không phục vụ hit → MISS |
| `bind` không điền được slot | MISS → Planner |
| Planner trả tool ngoài allowlist | `ToolRegistry.get` raise → fallback |
| Tool từ chối quyền | Dừng plan, fallback, ghi `care_events(TU_CHOI_QUYEN)` |
| `ModelGateway` timeout | Fallback; với `bao_trieu_chung` chuyển sang form |
| `OutputGuard` không đạt | Fallback; không write-back cache nào |
| Langfuse lỗi | Bỏ qua, không ảnh hưởng lượt chat |

## 5. Gợi ý kiểm thử ưu tiên

1. `PlanTemplateValidator` từ chối template còn uuid, ngày, tên thuốc, số đo cụ thể.
2. Template cache gọi tool với `ctx` của bệnh nhân B không đọc được dữ liệu bệnh nhân A.
3. `QueryCache` không trả hit khi tài liệu nguồn đã `THU_HOI`.
4. Intent `khan_cap` không gọi `ModelGateway.generate` cho câu trả lời.
4b. Tin vi phạm chính sách không chạm cache, plan cache hay LLM; `POL-SELFHARM` luôn mở hồ sơ.
5. `ChatReply` luôn có `cache_layer` và `plan_cache` để số liệu đánh giá không bị thiếu.
6. Câu có chỉ dấu cá nhân bị gán nhầm `kien_thuc_chung` vẫn không đọc/ghi query cache và vẫn có bước `get_active_plan`.

## 6. Chỉ dấu cá nhân (`personal_ref`)

Intent classifier (LLM) có thể gán "Symbicort **của tôi** xịt mấy nhát?" thành `kien_thuc_chung`. Nếu chỉ dựa vào intent thì câu này (a) đi vào query cache, câu trả lời cá nhân có thể bị phục vụ cho bệnh nhân khác; (b) thiếu evidence `ke_hoach`, Output Guard chặn tên thuốc → fallback oan.

A12 có thêm bộ phát hiện tất định `guards/personal_reference.py`, độc lập với intent:

- Khớp đại từ **gắn với dữ liệu của mình** ("của tôi", "thuốc mình", "tôi đang dùng", "bác sĩ dặn tôi") hoặc từ chỉ dữ liệu chỉ có trong hệ thống ("cữ thuốc", "tick", "đợt theo dõi", "tối nay uống thuốc gì"). Chữ "tôi" đơn lẻ không đủ ("tôi cần súc miệng không?" là câu chung); "bố tôi", "nhà tôi" bị loại.
- Ưu tiên recall: báo thừa chỉ mất cache và thêm một lần gọi tool; bỏ sót có thể rò dữ liệu.
- `personal_ref=True` → bỏ qua query cache (đọc và ghi); `ensure_plan_context` chèn `get_active_plan` vào **mọi** plan cá nhân (theo intent hoặc `personal_ref`), không tin planner hay template tự nhớ.
- Ghi vào `guard_result.personal_ref` để đo tỉ lệ intent và `personal_ref` bất đồng.

## 7. A12: kết hợp LLM và lưới an toàn khẩn cấp

`InputGuard.classify` chạy song song bốn tín hiệu: `PolicyChecker` (tất định), `red_flags.detect` (lexicon cờ đỏ kế thừa screener cũ), `personal_reference.detect` và LLM intent (`prompts/intent.md`, trả JSON `intent`, `khong_khan_vi`, `task_keywords`).

| LLM | Cờ đỏ lexicon | Kết quả |
|---|---|---|
| `khan_cap` | bất kỳ | `khan_cap` |
| khác, có `khong_khan_vi` ∈ {gia_dinh, phu_dinh, qua_khu, nguoi_khac} | có | giữ intent của LLM ("nếu bị tím môi thì sao?") |
| khác, không có lý do hợp lệ | có | nâng lên `khan_cap` |
| lỗi / JSON hỏng / intent lạ | có | `khan_cap` |
| lỗi / JSON hỏng / intent lạ | không | `degraded` → orchestrator trả fallback (không đoán intent) |

Rủi ro chỉ tăng: LLM có thể hạ một cờ đỏ của lexicon chỉ khi nêu lý do thuộc danh sách đóng. Trích triệu chứng (`prompts/extract.md`) trả `{trường: giá trị}` phẳng; `clean_extraction` bỏ trường lạ, sai kiểu, ngoài miền theo `observation.schemas.FIELD_SPECS` (khớp `asthma_v1.yaml`). LLM chỉ trích dữ liệu; A06 quyết định vùng.

## 8. Planner, plan cache và A10 trong code

- **Planner** (`planning/planner.py`): LLM với `prompts/planner.md`; chỉ giữ bước có tool trong allowlist, bỏ trùng, tối đa 3 bước, `ma_dot` luôn ghi đè từ `ctx`. LLM lỗi hoặc không có bước hợp lệ → `rule_plan` tất định. `ensure_plan_context` vẫn chèn `get_active_plan` cho câu cá nhân.
- **Trừu tượng hóa template** (`plan_cache.abstract_steps`): id trong `ctx` → `{ctx.*}`, câu hỏi gốc → `{slot.cau_hoi}`, ngày suy từ câu ("hôm nay", "hôm qua") → `{slot.ngay}`. Literal khác giữ nguyên để validator từ chối. Khi HIT, `rule_slots` điền lại slot bằng luật; slot không điền được → MISS.
- **Store** (`planning/repository.DbPlanTemplateStore`): exact theo `khoa_plan`, rồi gần đúng theo embedding `task_keywords` (cùng intent và versions, ngưỡng 0,92). Sau ≥ 5 lần dùng mà tỉ lệ thành công < 0,8 thì đặt `vo_hieu_luc`.
- **A10** (`knowledge.service`): chunk chỉ được phục vụ khi liên kết tới tài liệu `DA_DUYET` và mã băm lúc liên kết khớp nội dung hiện tại. `search` lọc theo điều kiện này. Cache hit phải qua `is_snapshot_valid` (mọi chunk trong snapshot còn duyệt, hash không đổi) và Output Guard chạy lại trên nội dung chunk hiện hành. `register_existing_chunks` đăng ký các chunk đã ingest thành tài liệu đã duyệt (gọi trong seed).
