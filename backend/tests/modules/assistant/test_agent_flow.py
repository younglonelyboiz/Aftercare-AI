"""Luồng agent mới (docs/SO_DO_AGENT_FAQ_CACHE.md): L1 seed → classify → L2 lọc theo intent → executor / planner."""
from __future__ import annotations

import uuid

from pydantic import BaseModel

from src.core.security import AuthContext
from src.modules.assistant.executors.types import ExecutorResult
from src.modules.assistant.schemas import (
    CacheLayerUsed, ChatTurn, Evidence, ExecutionPlan, GuardResult, Intent, PlanStep, SafetyStatus, ToolResult,
)
from src.modules.cache.seeds import SeedCache, SeedEntry, load_seeds
from tests.modules.assistant.test_graph import CTX, CountingClassify, FakeActivePlan, make

SEEDS = [
    SeedEntry("ANSWER", "S1", "Hen có lây không?", answer="Không lây."),
    SeedEntry("TEMPLATE", "danh_sach_thuoc_ke_hoach", "Tôi đang được kê những thuốc gì?", label="Thuốc của tôi"),
    SeedEntry("PLAN", "huong_dan_dung_thuoc", "Bác sĩ dặn tôi dùng thuốc thế nào?", label="Cách dùng thuốc"),
    SeedEntry("ACTION", "navigate:plan", "Mở kế hoạch điều trị", label="Mở Kế hoạch điều trị"),
    SeedEntry("ACTION", "xac_nhan_uong_thuoc", "Tôi uống thuốc rồi", label="Ghi nhận đã uống thuốc"),
]
MENU = ["danh_sach_thuoc_ke_hoach", "huong_dan_dung_thuoc", "xac_nhan_uong_thuoc"]


class RecordingSeeds(SeedCache):
    """L2 giả: ghi lại các loại entry được phép so, trả seed định sẵn (hoặc MISS)."""

    def __init__(self, hit_code=None):
        super().__init__(SEEDS, MENU, embed=lambda t: (1.0,))
        self.kinds_seen = []
        self._hit = hit_code

    def semantic(self, text, kinds):
        self.kinds_seen.append(tuple(kinds))
        e = self.find(self._hit) if self._hit else None
        return (e, 0.9) if e is not None and e.kind in kinds else None


class RecordingGuard:
    def __init__(self, passed=True):
        self.calls = []
        self.passed = passed

    def check(self, answer, evidence, require_grounding=True):
        self.calls.append(require_grounding)
        return GuardResult(passed=self.passed and bool(answer.strip()) and bool(evidence))


class FakeExecutor:
    def __init__(self, result=None):
        self.calls = []
        self.result = result

    def __call__(self, code, ctx, ma_dot, now):
        self.calls.append(code)
        if self.result is not None:
            return self.result
        if code.startswith("navigate:"):
            return ExecutorResult(True, "ACTION", code, {"tab": code.split(":")[1]})
        if code == "xac_nhan_uong_thuoc":
            item = {"ten": "Thuốc thử", "payload": {"med_key": "m1", "ngay_du_kien": "2026-12-11", "gio_du_kien": "08:00"},
                    "idempotency_key": f"{ma_dot}:m1:2026-12-11:08:00"}
            return ExecutorResult(True, "ACTION", code, {"ngay": "2026-12-11", "items": [item]}, "Chọn liều.")
        return ExecutorResult(True, "TEMPLATE", code, {"ngay": "2026-12-11"}, "Thuốc theo lịch:\nThuốc thử.",
                              (Evidence("ke_hoach", "kh1", "Thuốc thử.", "h"),))


class LogArgs(BaseModel):
    ma_dot: str
    ngay: str | None = None


class FakeLogs:
    name = "get_medication_logs"
    description = "fake"
    args_schema = LogArgs

    def __init__(self):
        self.calls = 0

    def run(self, args, ctx):
        self.calls += 1
        return ToolResult(self.name, ok=True, data=[{"med_key": "m1", "ngay_du_kien": "2026-12-10",
                                                      "gio_du_kien": "08:00", "dung_thuc_te_luc": None}])


class NoPlan(FakeActivePlan):
    def run(self, args, ctx):
        self.calls += 1
        return ToolResult(self.name, ok=True, data=None)


class FakePlanner:
    def __init__(self, steps):
        self.steps = steps
        self.seen_tools = None
        self.last_used_llm = False

    def plan(self, text, intent, ctx, tools, today=None):
        self.today = today
        self.seen_tools = sorted(t.name for t in tools)
        self.last_used_llm = True
        return ExecutionPlan(steps=tuple(PlanStep(n, {"ma_dot": "BỊA"}) for n in self.steps), source="PLANNER")


def ask(o, text="hỏi", action=None, ctx=CTX):
    return o.handle(ChatTurn(None, text, action), ctx)


# ---------- định tuyến intent -> L2 lọc loại entry ----------

def test_kien_thuc_chung_l2_chi_so_answer():
    seeds = RecordingSeeds()
    o, d, search = make(Intent.KIEN_THUC_CHUNG, seeds=seeds)
    r = ask(o, "hen có di truyền không")
    assert seeds.kinds_seen == [("ANSWER",)]
    assert r.cache_layer == CacheLayerUsed.MISS and search.calls == 1, "MISS kiến thức chung -> RAG"


def test_ca_nhan_l2_chi_so_seed_ca_nhan_va_hit_template_chay_executor():
    seeds = RecordingSeeds(hit_code="danh_sach_thuoc_ke_hoach")
    ex, guard = FakeExecutor(), RecordingGuard()
    o, d, search = make(Intent.CA_NHAN_KE_HOACH, seeds=seeds, run_task=ex)
    d.output_guard = guard
    o = type(o)(d)
    r = ask(o, "đơn của tôi có những thuốc nào")
    assert seeds.kinds_seen == [("TEMPLATE", "PLAN", "ACTION")]
    assert ex.calls == ["danh_sach_thuoc_ke_hoach"] and r.cache_layer == CacheLayerUsed.L2
    assert guard.calls == [], "TEMPLATE (0 LLM) không qua output_guard"
    assert r.text.startswith("Thuốc theo lịch") and d.gateway.calls == 0 and search.calls == 0


def test_cau_kien_thuc_khong_kich_hoat_thao_tac():
    seeds = RecordingSeeds(hit_code="navigate:plan")  # seed ACTION gần nhất nhưng intent kiến thức chung
    ex = FakeExecutor()
    o, *_ = make(Intent.KIEN_THUC_CHUNG, seeds=seeds, run_task=ex)
    r = ask(o, "kế hoạch hành động hen là gì")
    assert ex.calls == [] and r.action_card is None


# ---------- L1 ----------

def test_l1_template_khong_classify_khong_guard():
    ex, guard = FakeExecutor(), RecordingGuard()
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(SEEDS, MENU), run_task=ex)
    d.input_guard.__class__ = CountingClassify
    d.output_guard = guard
    o = type(o)(d)
    CountingClassify.calls = 0
    r = ask(o, "Tôi đang được kê những thuốc gì")
    assert CountingClassify.calls == 0 and ex.calls == ["danh_sach_thuoc_ke_hoach"]
    assert guard.calls == [] and r.cache_layer == CacheLayerUsed.L1 and r.intent == Intent.CA_NHAN_KE_HOACH


def test_action_khong_nam_trong_l1():
    sc = SeedCache(SEEDS, MENU)
    assert sc.exact("Tôi uống thuốc rồi") is None and sc.exact("Mở kế hoạch điều trị") is None
    assert sc.exact("hen co lay khong").code == "S1"


def test_l1_plan_doc_tool_co_dinh_va_guard_day_du():
    plan_tool, guard = FakeActivePlan(), RecordingGuard()
    o, d, search = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(SEEDS, MENU), extra_tools=(plan_tool,))
    d.output_guard = guard
    o = type(o)(d)
    r = ask(o, "Bác sĩ dặn tôi dùng thuốc thế nào?")
    assert plan_tool.calls == 1 and search.calls == 0, "PLAN chỉ dùng tool chỉ-đọc, không search_knowledge"
    assert d.gateway.calls == 1 and guard.calls == [True], "PLAN giữ OUT-GROUNDING"
    assert r.guard_result["planner"] == {"used_llm": False, "tools": ["get_active_plan"], "source": "PLAN_SEED"}
    assert r.suggestions == ()


# ---------- ACTION ----------

def test_action_type_truc_tiep_khong_classify_tra_the():
    ex = FakeExecutor()
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(SEEDS, MENU), run_task=ex)
    d.input_guard.__class__ = CountingClassify
    o = type(o)(d)
    CountingClassify.calls = 0
    r = ask(o, "Ghi nhận đã uống thuốc", action="xac_nhan_uong_thuoc")
    assert CountingClassify.calls == 0 and d.gateway.calls == 0
    card = r.action_card
    assert card["type"] == "xac_nhan_uong_thuoc" and card["endpoint"] == f"/episodes/{CTX.ma_dot}/medications"
    assert card["items"][0]["idempotency_key"] == f"{CTX.ma_dot}:m1:2026-12-11:08:00"
    assert r.text == "Chọn liều." and r.safety_status == SafetyStatus.DUOC_PHEP


def test_action_navigate_va_ngoai_whitelist():
    ex = FakeExecutor()
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(SEEDS, MENU), run_task=ex)
    r = ask(o, "Mở Kế hoạch", action="navigate:plan")
    assert r.action_card == {"type": "navigate", "code": "navigate:plan", "tab": "plan",
                             "label": "Mở Kế hoạch điều trị", "auto": True}
    r2 = ask(o, "Mở admin", action="navigate:admin")
    assert r2.action_card is None and ex.calls == ["navigate:plan"], "mã ngoài whitelist xử lý như câu thường"


def test_action_kem_co_do_thi_bo_action_di_classify():
    ex = FakeExecutor()
    o, d, _ = make(Intent.KHAN_CAP, seeds=SeedCache(SEEDS, MENU), run_task=ex)
    r = ask(o, "môi tím tái", action="xac_nhan_uong_thuoc")
    assert ex.calls == [] and r.text == "KHAN"


def test_action_l2_hit_qua_classify():
    ex = FakeExecutor()
    o, *_ = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(hit_code="navigate:plan"), run_task=ex)
    r = ask(o, "cho tôi xem trang kế hoạch")
    assert ex.calls == ["navigate:plan"] and r.action_card["tab"] == "plan"


# ---------- lỗi -> canned_reply ----------

def test_executor_loi_thi_fallback():
    ex = FakeExecutor(ExecutorResult(False, "TEMPLATE", "danh_sach_thuoc_ke_hoach", fallback_reason="no_plan"))
    o, *_ = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(SEEDS, MENU), run_task=ex)
    r = ask(o, "Tôi đang được kê những thuốc gì?")
    assert r.text == "FALLBACK" and r.guard_result["fallback_reason"] == "EXECUTOR:no_plan"


def test_template_khong_bi_guard_chan():
    """Guard luôn chặn vẫn không ảnh hưởng TEMPLATE, vì TEMPLATE không đi qua output_guard."""
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(SEEDS, MENU), run_task=FakeExecutor())
    d.output_guard = RecordingGuard(passed=False)
    o = type(o)(d)
    assert ask(o, "Tôi đang được kê những thuốc gì?").text.startswith("Thuốc theo lịch")


def test_khong_co_dot_thi_fallback():
    ctx = AuthContext(user_id=uuid.uuid4(), role="benh_nhan", patient_id=uuid.uuid4(), ma_dot=None)
    ex = FakeExecutor()
    o, *_ = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(SEEDS, MENU), run_task=ex)
    assert ask(o, "Tôi đang được kê những thuốc gì?", ctx=ctx).text == "FALLBACK" and ex.calls == []


# ---------- cá nhân L2 MISS -> planner chọn tool chỉ-đọc + menu ----------

def test_ca_nhan_miss_goi_planner_voi_allowlist_chi_doc_va_kem_goi_y():
    plan_tool, logs = FakeActivePlan(), FakeLogs()
    planner, guard = FakePlanner(["get_active_plan", "get_medication_logs"]), RecordingGuard()
    o, d, search = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(), extra_tools=(plan_tool, logs),
                        planner=planner)
    d.output_guard = guard
    o = type(o)(d)
    r = ask(o, "hôm qua tôi quên thuốc sáng phải không")
    assert planner.seen_tools == ["get_active_plan", "get_medication_logs"], "không đưa search_knowledge cho planner"
    assert plan_tool.calls == 1 and logs.calls == 1 and search.calls == 0
    assert guard.calls == [True] and d.gateway.calls == 1
    assert [x.get("action_type") or x.get("text") for x in r.suggestions] == [
        "Tôi đang được kê những thuốc gì?", "Bác sĩ dặn tôi dùng thuốc thế nào?", "xac_nhan_uong_thuoc"]
    assert r.guard_result["planner"] == {"used_llm": True, "tools": ["get_active_plan", "get_medication_logs"],
                                         "source": "PLANNER"}
    assert r.cache_layer == CacheLayerUsed.MISS


def test_planner_tra_tool_ngoai_allowlist_bi_bo():
    plan_tool = FakeActivePlan()
    planner = FakePlanner(["search_knowledge", "ghi_log_thuoc", "get_active_plan"])
    o, d, search = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(), extra_tools=(plan_tool,), planner=planner)
    r = ask(o, "liều thuốc của tôi tuần trước có đổi không")
    assert search.calls == 0 and plan_tool.calls == 1
    assert r.guard_result["planner"]["tools"] == ["get_active_plan"]


def test_planner_khong_co_ke_hoach_thi_canned_kem_goi_y():
    o, d, _ = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(), extra_tools=(NoPlan(),),
                   planner=FakePlanner(["get_active_plan"]))
    r = ask(o, "kết quả xét nghiệm của tôi thế nào")
    assert r.text == "FALLBACK" and d.gateway.calls == 0 and len(r.suggestions) == 3


def test_planner_mac_dinh_rule_plan_khi_khong_co_planner():
    plan_tool = FakeActivePlan()
    o, d, _ = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(), extra_tools=(plan_tool,))
    r = ask(o, "bác sĩ nào phụ trách tôi")
    assert plan_tool.calls == 1 and r.guard_result["planner"]["used_llm"] is False


def test_seed_cache_tat_ca_nhan_di_retrieve_nhu_cu():
    plan_tool = FakeActivePlan()
    o, d, search = make(Intent.CA_NHAN_KE_HOACH, seeds=SeedCache(SEEDS, MENU, enabled=False),
                        extra_tools=(plan_tool,))
    r = ask(o, "Tôi đang được kê những thuốc gì?")
    assert search.calls == 1 and plan_tool.calls == 1 and r.cache_layer == CacheLayerUsed.BO_QUA


def test_finalize_khong_ghi_cache():
    from src.modules.cache.service import QueryCache

    class SpyCache(QueryCache):
        writes = 0

        def write(self, entry):
            SpyCache.writes += 1

    o, *_ = make(Intent.KIEN_THUC_CHUNG, qcache=SpyCache(enabled=True))
    ask(o, "hen là gì")
    assert SpyCache.writes == 0


# ---------- SeedCache ----------

def test_seed_cache_l2_loc_loai_va_nguong():
    vec = {"Hen có lây không?": (1.0, 0.0), "Tôi đang được kê những thuốc gì?": (0.0, 1.0)}
    sc = SeedCache(SEEDS[:2], embed=lambda t: vec.get(t, (0.5, 0.866)), threshold=0.82,
                   answer_guard=lambda q, s: True)
    assert sc.semantic("q", ("ANSWER",)) is None, "cos 0.5 < 0.82"
    e, score = sc.semantic("q", ("TEMPLATE", "PLAN", "ACTION"))
    assert e.code == "danh_sach_thuoc_ke_hoach" and 0.82 <= score < 0.9
    low = SeedCache(SEEDS[:2], embed=lambda t: vec.get(t, (0.6, 0.8)), threshold=0.82)
    assert low.semantic("q", ("TEMPLATE",)) is None, "cos 0.8 < 0.82 -> MISS"


def test_seed_cache_loi_embed_la_miss_va_tat_la_miss():
    sc = SeedCache(SEEDS, embed=lambda t: (_ for _ in ()).throw(RuntimeError("model")))
    assert sc.semantic("q", ("ANSWER",)) is None
    assert SeedCache(SEEDS, enabled=False).exact("Hen có lây không?") is None


def test_file_seed_day_du():
    entries, menu = load_seeds()
    kinds = {e.kind for e in entries}
    assert kinds == {"ANSWER", "TEMPLATE", "PLAN", "ACTION"}
    assert sum(e.kind == "ANSWER" for e in entries) == 22 and len(menu) == 8
    sc = SeedCache(entries, menu)
    assert len(sc.faq()) == 22 and all(("text" in m) != ("action_type" in m) for m in sc.menu())
    assert all(sc.exact(f["text"]).kind == "ANSWER" for f in sc.faq()), "bấm chip FAQ phải trúng L1"
    assert all(sc.exact(m["text"]) is not None for m in sc.menu() if "text" in m), "nút menu phải trúng L1"


# ---------- 3 lỗi do bộ đánh giá phát hiện ----------

def test_moi_cau_seed_ca_nhan_trung_l1_khong_cong_personal_reference():
    """Lỗi 1: L1 không còn cổng local_signals / personal_reference; mọi câu seed TEMPLATE / PLAN / ANSWER trúng L1."""
    entries, menu = load_seeds()
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=SeedCache(entries, menu), personal=True,
                   run_task=FakeExecutor(), extra_tools=(FakeActivePlan(), FakeLogs()))
    d.input_guard.__class__ = CountingClassify
    o = type(o)(d)
    CountingClassify.calls = 0
    for e in entries:
        if e.kind != "ACTION":
            r = ask(o, e.question)
            assert r.cache_layer == CacheLayerUsed.L1, e.question
    assert CountingClassify.calls == 0


def test_template_khong_qua_output_guard():
    """TEMPLATE là khung điền số liệu (0 LLM): tới thẳng finalize, không có kết quả output guard."""
    text = "Lịch tái khám sắp tới: ngày 15/12/2026 lúc 08:00. Nơi tái khám: Phòng khám Hô hấp. Còn 4 ngày theo lịch."
    ex = FakeExecutor(ExecutorResult(True, "TEMPLATE", "lich_tai_kham_tiep_theo", {"trang_thai": "sap_toi"}, text))
    seeds = SeedCache([SeedEntry("TEMPLATE", "lich_tai_kham_tiep_theo", "Khi nào tôi tái khám?")])
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=seeds, run_task=ex)
    guard = RecordingGuard()
    d.output_guard = guard
    o = type(o)(d)
    r = ask(o, "Khi nào tôi tái khám?")
    assert r.text == text and guard.calls == []
    assert r.guard_result["output"] is None and r.guard_result["fallback_reason"] is None


def test_nhanh_ca_nhan_cosine_thuan_khong_guard_faq():
    """Lỗi 3: seed cá nhân so bằng cosine thuần, không qua prefilter / Guard v3 của FAQ."""
    calls = []
    sc = SeedCache(SEEDS, embed=lambda t: (1.0, 0.0),
                   answer_guard=lambda q, s: calls.append(s) or False)
    e, score = sc.semantic("Tôi uống thuốc xong rồi nhé", ("TEMPLATE", "PLAN", "ACTION"))
    assert e.kind in ("TEMPLATE", "PLAN", "ACTION") and score >= 0.82 and calls == []
    assert sc.semantic("hen lây không", ("ANSWER",)) is None and calls == ["Hen có lây không?"]


# ---------- mốc thời gian + ngày cho planner ----------

def test_time_shifted_bo_hit_seed_gan_moc_thoi_gian():
    from src.modules.assistant.orchestrator.nodes import time_shifted
    assert time_shifted("Hôm qua tôi đã uống đủ thuốc chưa", "doi_chieu_thuoc_hom_nay")
    assert time_shifted("Tuần trước tôi uống thuốc có đều không", "bao_cao_tuan_thu_tuan")
    assert time_shifted("hom kia toi con thieu lieu nao", "thuoc_con_thieu_hom_nay")
    assert not time_shifted("Tuần này tôi uống thuốc có đều không?", "bao_cao_tuan_thu_tuan")
    assert not time_shifted("Hôm nay tôi đã uống thuốc đủ chưa?", "doi_chieu_thuoc_hom_nay")
    assert not time_shifted("Hôm qua tôi được kê thuốc gì", "danh_sach_thuoc_ke_hoach")  # seed không gắn mốc


def test_planner_nhan_ngay_hom_nay_tu_dong_ho():
    from datetime import datetime, timezone
    from src.modules.assistant.planning.planner import Planner

    class LLM:
        system = None

        def generate(self, prompt, *, system=None, **kw):
            LLM.system = system
            from types import SimpleNamespace
            return SimpleNamespace(text='{"steps": []}')

    from src.modules.assistant.schemas import Intent
    Planner(LLM()).plan("Hôm qua tôi quên liều nào", Intent.CA_NHAN_KE_HOACH, CTX, [], today="2026-12-11")
    assert "hôm nay là 2026-12-11" in LLM.system
    assert "search_knowledge" not in LLM.system


def test_planner_tra_rong_khong_roi_ve_rule_plan():
    """LLM nói không tool nào có dữ liệu -> kế hoạch rỗng (canned_reply + menu), không chạy get_active_plan."""
    from types import SimpleNamespace
    from src.modules.assistant.executors.registry import executor_tools
    from src.modules.assistant.planning.planner import Planner
    from src.modules.assistant.schemas import Intent

    class LLM:
        def __init__(self, text):
            self.text = text

        def generate(self, prompt, **kw):
            if self.text is None:
                raise RuntimeError("LLM lỗi")
            return SimpleNamespace(text=self.text)

    specs = executor_tools().specs()
    p = Planner(LLM('{"steps": []}'))
    plan = p.plan("Bác sĩ phụ trách tôi là ai", Intent.CA_NHAN_KE_HOACH, CTX, specs, today="2026-12-11")
    assert plan.steps == () and p.last_used_llm
    p = Planner(LLM(None))  # LLM lỗi -> kế hoạch rỗng (canned_reply + menu), không chạy get_active_plan mù
    plan = p.plan("Bác sĩ phụ trách tôi là ai", Intent.CA_NHAN_KE_HOACH, CTX, specs, today="2026-12-11")
    assert plan.source == "PLANNER" and not p.last_used_llm and plan.steps == ()
