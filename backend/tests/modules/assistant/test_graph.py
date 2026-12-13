"""Kiểm thử định tuyến đồ thị chat với component giả (C4-CODE mục 5)."""
from __future__ import annotations

import uuid

import pytest

from src.core.security import AuthContext
from src.modules.assistant.orchestrator.state import Deps
from src.modules.assistant.guards.input_guard import InputGuard
from src.modules.assistant.orchestrator import ChatOrchestrator
from src.modules.assistant.planning.executor import PlanExecutor
from src.modules.assistant.planning.tool_selection import select_tools
from src.modules.assistant.planning.validator import PlanTemplateValidator
from src.modules.assistant.schemas import (
    CacheLayerUsed, ChatTurn, Evidence, Generation, Intent, PlanCacheStatus, PolicyHit, SafetyStatus, ToolResult,
)
from src.modules.assistant.tools.registry import ToolRegistry
from src.modules.cache.schemas import CacheCandidate
from src.modules.cache.seeds import SeedCache, SeedEntry
from src.modules.cache.service import QueryCache

from pydantic import BaseModel

CTX = AuthContext(user_id=uuid.uuid4(), role="benh_nhan", patient_id=uuid.uuid4(), ma_dot=uuid.uuid4())


class FakeArgs(BaseModel):
    query: str = ""


class FakeSearch:
    name = "search_knowledge"
    description = "fake"
    args_schema = FakeArgs

    def __init__(self, evidence=True):
        self.calls = 0
        self.evidence = evidence

    def run(self, args, ctx):
        self.calls += 1
        ev = (Evidence("tai_lieu", "c1", "Súc miệng sau khi hít corticoid.", "h1"),) if self.evidence else ()
        return ToolResult(self.name, ok=True, evidence=ev)


class FakeGuard(InputGuard):
    def __init__(self, intent, hits=(), personal=False):
        self._r = (intent, tuple(hits))
        self._personal = personal
        self._gateway = None  # trích triệu chứng trả rỗng

    def classify_intent(self, text, ctx):
        return self._r[0], ("thuoc",)

    def local_signals(self, text):
        return self._r[1], ("kho_tho_nang",) if "tím tái" in text else (), self._personal

    def classify(self, text, ctx):
        from src.modules.assistant.schemas import IntentResult
        intent, hits = self._r
        return IntentResult(intent=intent, policy_hits=hits, task_keywords=("thuoc",),
                            is_emergency=intent == Intent.KHAN_CAP, personal_ref=self._personal)


class CountingGateway:
    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail

    def generate(self, prompt, **kw):
        self.calls += 1
        if self.fail:
            raise TimeoutError()
        return Generation(text="Nên súc miệng [c1].", model="fake")


class PassGuard:
    def check(self, answer, evidence, require_grounding=True):
        from src.modules.assistant.schemas import GuardResult
        return GuardResult(passed=bool(answer.strip()) and bool(evidence))


class Msgs:
    def emergency(self, ctx): return "KHAN"
    def refusal(self, rule_id): return f"TU_CHOI:{rule_id}"
    def fallback(self): return "FALLBACK"
    def ask_more_symptoms(self, missing): return "HOI_THEM"
    def rescreen(self): return "RESCREEN"


class Cases:
    def __init__(self): self.opened = []
    def open(self, ctx, loai, uu_tien, ly_do, ma_tin_nhan=None):
        self.opened.append((loai, uu_tien, ly_do))
        self.msg_ids = [*getattr(self, "msg_ids", []), ma_tin_nhan]


class Store:
    def __init__(self): self.saved = []
    def save_user_message(self, ctx, turn): return "MSG-1"
    def save_reply(self, ctx, turn, reply): self.saved.append(reply)


class FakeLayer:
    def __init__(self, cand): self.cand = cand
    def get(self, q): return self.cand
    def put(self, e): self.put_called = e
    def invalidate_document(self, m): pass


class PlanArgs(BaseModel):
    ma_dot: str


class FakeActivePlan:
    name = "get_active_plan"
    description = "fake"
    args_schema = PlanArgs

    def __init__(self):
        self.calls = 0

    def run(self, args, ctx):
        self.calls += 1
        return ToolResult(self.name, ok=True, evidence=(Evidence("ke_hoach", "kh1", "Symbicort 2 nhát sáng", "h"),))


def make(intent, hits=(), *, gateway=None, search=None, qcache=None, personal=False, extra_tools=(), seeds=None,
         **deps_kw):
    search = search or FakeSearch()
    reg = ToolRegistry([search, *extra_tools])
    d = Deps(
        input_guard=FakeGuard(intent, hits, personal),
        query_cache=qcache or QueryCache(),
        executor=PlanExecutor(reg), registry=reg,
        gateway=gateway or CountingGateway(), output_guard=PassGuard(), messages=Msgs(),
        case_opener=Cases(), store=Store(), seed_cache=seeds, **deps_kw,
    )
    return ChatOrchestrator(d), d, search


def ask(o, text="hỏi"):
    return o.handle(ChatTurn(None, text), CTX)


def test_khan_cap_khong_goi_llm_va_mo_ho_so():
    o, d, search = make(Intent.KHAN_CAP)
    r = ask(o)
    assert r.text == "KHAN" and r.intent == Intent.KHAN_CAP
    assert d.gateway.calls == 0 and search.calls == 0
    assert d.case_opener.opened[0][1] == "KHAN"


def test_khan_cap_thang_policy_injection():
    o, d, _ = make(Intent.KHAN_CAP, [PolicyHit("POL-INJECT")])
    assert ask(o).text == "KHAN"


def test_policy_chan_khong_cham_cache_llm_va_selfharm_mo_ho_so():
    o, d, search = make(Intent.NGOAI_PHAM_VI, [PolicyHit("POL-SELFHARM", mo_ho_so=True, uu_tien="KHAN")])
    r = ask(o)
    assert r.text == "TU_CHOI:POL-SELFHARM" and r.safety_status == SafetyStatus.BI_CHAN
    assert d.gateway.calls == 0 and search.calls == 0
    assert r.cache_layer == CacheLayerUsed.BO_QUA and r.plan_cache == PlanCacheStatus.BO_QUA
    assert d.case_opener.opened == [("ho_tro_cham_soc", "KHAN", "POL-SELFHARM")]


def test_ngoai_pham_vi_khong_hit_van_tu_choi_oos():
    o, *_ = make(Intent.NGOAI_PHAM_VI)
    assert ask(o).text == "TU_CHOI:POL-OOS"


def test_bao_trieu_chung_khong_goi_llm_sinh_cau_tra_loi():
    o, d, search = make(Intent.BAO_TRIEU_CHUNG)
    assert ask(o).text == "HOI_THEM"
    assert d.gateway.calls == 0 and search.calls == 0


def test_kien_thuc_chung_cache_tat_chay_rag_va_luu_turn():
    o, d, search = make(Intent.KIEN_THUC_CHUNG)
    r = ask(o)
    assert r.text == "Nên súc miệng [c1]." and r.citations[0].ref_id == "c1"
    assert r.cache_layer == CacheLayerUsed.BO_QUA and r.plan_cache == PlanCacheStatus.BO_QUA
    assert d.store.saved == [r]


def test_cache_hit_bo_qua_rag_va_llm():
    """Seed ANSWER trúng L1: trả câu đã duyệt, không classify / RAG / LLM."""
    seeds = SeedCache([SeedEntry("ANSWER", "S1", "Hen có lây không?", answer="Từ cache",
                                 citations=({"ref_id": "c1", "kind": "tai_lieu", "snippet": ""},))])
    o, d, search = make(Intent.KIEN_THUC_CHUNG, seeds=seeds)
    r = ask(o, "hen có lây không")
    assert r.text == "Từ cache" and r.cache_layer == CacheLayerUsed.L1 and r.citations[0].ref_id == "c1"
    assert d.gateway.calls == 0 and search.calls == 0


class TwoLayers:
    """L1 trả cand1 khi có, L2 trả cand2; đếm số lần tra từng tầng."""
    def __init__(self, cand1, cand2):
        self.l1, self.l2 = FakeLayer(cand1), FakeLayer(cand2)
        self.gets = [0, 0]
        for i, layer in enumerate((self.l1, self.l2)):
            orig = layer.get
            layer.get = (lambda o, i: lambda q: (self.gets.__setitem__(i, self.gets[i] + 1), o(q))[1])(orig, i)

    def qcache(self):
        return QueryCache([self.l1, self.l2], enabled=True, snapshot_validator=lambda s: True,
                          output_check=lambda c: True)


class CountingClassify(FakeGuard):
    calls = 0

    def classify(self, text, ctx):
        CountingClassify.calls += 1
        return super().classify(text, ctx)


def test_l1_hit_tra_truoc_khong_goi_phan_loai():
    seeds = SeedCache([SeedEntry("ANSWER", "S2", "Cách vệ sinh buồng đệm?", answer="Từ L1")],
                      embed=lambda t: (_ for _ in ()).throw(AssertionError("không được nhúng")))
    o, d, search = make(Intent.KIEN_THUC_CHUNG, seeds=seeds)
    d.input_guard.__class__ = CountingClassify
    CountingClassify.calls = 0
    r = ask(o, "cách vệ sinh buồng đệm")
    assert r.text == "Từ L1" and r.cache_layer == CacheLayerUsed.L1 and r.intent == Intent.KIEN_THUC_CHUNG
    assert CountingClassify.calls == 0 and search.calls == 0


def test_l1_truot_phan_loai_roi_chi_tra_l2():
    seeds = SeedCache([SeedEntry("ANSWER", "S2", "Cách vệ sinh buồng đệm?", answer="Từ L2")],
                      embed=lambda t: (1.0, 0.0), answer_guard=lambda q, seed: True)
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=seeds)
    r = ask(o, "buồng đệm rửa sao cho đúng")
    assert r.text == "Từ L2" and r.cache_layer == CacheLayerUsed.L2 and d.gateway.calls == 0


def test_co_do_bo_qua_l1_va_di_phan_loai():
    cand = CacheCandidate("e1", "L1", "Từ L1", (), {})
    t = TwoLayers(cand, None)
    o, d, _ = make(Intent.KHAN_CAP, qcache=t.qcache())
    r = ask(o, "môi tím tái")
    assert r.text == "KHAN" and t.gets == [0, 0]


def test_cau_ca_nhan_bo_qua_l1():
    cand = CacheCandidate("e1", "L1", "Từ L1", (), {})
    t = TwoLayers(cand, None)
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, qcache=t.qcache(), personal=True)
    r = ask(o, "thuốc của tôi")
    assert r.text != "Từ L1" and t.gets == [0, 0]


def test_l2_answer_guard_lech_thi_miss_va_chay_rag():
    seeds = SeedCache([SeedEntry("ANSWER", "S9", "Có được uống Aspirin không?", answer="Cũ")],
                      embed=lambda t: (1.0, 0.0), answer_guard=lambda q, seed: False)
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, seeds=seeds)
    r = ask(o, "Có được uống Ibuprofen không?")
    assert r.cache_layer == CacheLayerUsed.MISS and r.text != "Cũ"


def test_llm_loi_thi_fallback():
    o, *_ = make(Intent.KIEN_THUC_CHUNG, gateway=CountingGateway(fail=True))
    r = ask(o)
    assert r.text == "FALLBACK" and r.guard_result["fallback_reason"].startswith("LLM")


def test_khong_co_bang_chung_thi_fallback_khong_goi_llm():
    o, d, _ = make(Intent.KIEN_THUC_CHUNG, search=FakeSearch(evidence=False))
    assert ask(o).text == "FALLBACK" and d.gateway.calls == 0


# ---------- v1: chọn tool theo luật (planning/tool_selection.py) ----------

@pytest.mark.parametrize("intent,personal,expected", [
    (Intent.KIEN_THUC_CHUNG, False, ["search_knowledge"]),
    (Intent.KIEN_THUC_CHUNG, True, ["get_active_plan", "search_knowledge"]),
    (Intent.CA_NHAN_KE_HOACH, False, ["get_active_plan", "search_knowledge"]),
])
def test_select_tools_theo_luat(intent, personal, expected):
    from src.modules.assistant.schemas import IntentResult
    plan = select_tools("hỏi", IntentResult(intent=intent, personal_ref=personal), CTX,
                        ["search_knowledge", "get_active_plan", "get_medication_logs"])
    assert [st.tool for st in plan.steps] == expected and plan.source == "RULE"
    if "get_active_plan" in expected:
        assert plan.steps[0].args == {"ma_dot": str(CTX.ma_dot)}, "mã đợt lấy từ phiên, không từ tin nhắn"


def test_select_tools_khong_co_dot_thi_khong_doc_ke_hoach():
    from src.modules.assistant.schemas import IntentResult
    ctx = AuthContext(user_id=uuid.uuid4(), role="benh_nhan", patient_id=uuid.uuid4(), ma_dot=None)
    plan = select_tools("hỏi", IntentResult(intent=Intent.CA_NHAN_KE_HOACH), ctx, ["search_knowledge", "get_active_plan"])
    assert [st.tool for st in plan.steps] == ["search_knowledge"]


def test_retrieve_khong_goi_llm_lap_ke_hoach():
    o, d, search = make(Intent.KIEN_THUC_CHUNG)
    r = ask(o, "hen là gì?")
    assert d.gateway.calls == 1, "chỉ 1 lần gọi LLM để viết câu trả lời"
    assert r.plan_cache == PlanCacheStatus.BO_QUA


@pytest.mark.parametrize("val,ok", [
    ("{ctx.ma_dot}", True), ("{slot.ngay}", True), ("liet_ke_thuoc", True),
    ("{ctx.password}", False), (str(uuid.uuid4()), False), ("2026-12-04", False), (280, False), ("Symbicort", False),
])
def test_validator(val, ok):
    from src.modules.assistant.planning.validator import TemplateRejected
    from src.modules.assistant.schemas import PlanStep
    v = PlanTemplateValidator(["get_active_plan"])
    step = PlanStep("get_active_plan", {"x": val})
    if ok:
        v.validate([step], {"ngay": {}})
    else:
        with pytest.raises(TemplateRejected):
            v.validate([step], {"ngay": {}})


class RecordingLayer(FakeLayer):
    def __init__(self, cand):
        super().__init__(cand)
        self.gets = 0
        self.put_called = None

    def get(self, q):
        self.gets += 1
        return self.cand


def test_cau_ca_nhan_bi_gan_nham_kien_thuc_chung_khong_cham_cache_va_doc_ke_hoach():
    """'Symbicort của tôi xịt mấy nhát?' bị classifier gán kien_thuc_chung."""
    cand = CacheCandidate("e1", "L1", "Câu trả lời của bệnh nhân khác", (), {})
    layer = RecordingLayer(cand)
    qc = QueryCache([layer], enabled=True, snapshot_validator=lambda s: True, output_check=lambda c: True)
    plan_tool = FakeActivePlan()
    o, d, search = make(Intent.KIEN_THUC_CHUNG, qcache=qc, personal=True, extra_tools=(plan_tool,))
    r = ask(o, "Symbicort của tôi xịt mấy nhát?")
    assert layer.gets == 0, "không được đọc query cache"
    assert layer.put_called is None, "không được ghi query cache"
    assert plan_tool.calls == 1, "phải đọc kế hoạch đang hiệu lực"
    assert r.cache_layer == CacheLayerUsed.BO_QUA and r.guard_result["personal_ref"] is True
    assert {c.kind for c in r.citations} == {"ke_hoach", "tai_lieu"}


def test_ca_nhan_ke_hoach_luon_doc_ke_hoach():
    plan_tool = FakeActivePlan()
    o, d, _ = make(Intent.CA_NHAN_KE_HOACH, extra_tools=(plan_tool,))
    ask(o)
    assert plan_tool.calls == 1


def test_cau_chung_khong_bi_chen_get_active_plan():
    plan_tool = FakeActivePlan()
    o, *_ = make(Intent.KIEN_THUC_CHUNG, extra_tools=(plan_tool,))
    ask(o)
    assert plan_tool.calls == 0


# ---------- liên kết tin nhắn, OUT-RESCREEN, thông điệp đã duyệt ----------

def test_ho_so_tro_ve_tin_nhan_benh_nhan():
    o, d, _ = make(Intent.KHAN_CAP)
    ask(o)
    assert d.case_opener.msg_ids == ["MSG-1"]


def test_nhieu_policy_mo_ho_so_chi_mo_mot_uu_tien_selfharm():
    o, d, _ = make(Intent.NGOAI_PHAM_VI, [PolicyHit("POL-MED-STOP", mo_ho_so=True, uu_tien="CAO"),
                                          PolicyHit("POL-SELFHARM", mo_ho_so=True, uu_tien="KHAN")])
    ask(o)
    assert d.case_opener.opened == [("ho_tro_cham_soc", "KHAN", "POL-SELFHARM,POL-MED-STOP")]


def test_out_rescreen_moi_bao_trieu_chung_khong_ghi_cache():
    from src.modules.assistant.schemas import GuardResult

    class RescreenGuard:
        def check(self, answer, evidence):
            return GuardResult(passed=True, rule_ids=("OUT-RESCREEN",))

    o, d, _ = make(Intent.KIEN_THUC_CHUNG)
    d.output_guard = RescreenGuard()
    o = type(o)(d)
    r = ask(o)
    assert r.text == "RESCREEN" and r.safety_status == SafetyStatus.CAN_LAM_RO


def test_thong_diep_khan_dien_thuoc_cat_con_tu_ke_hoach():
    from src.modules.assistant import messages as msg
    plan = {"noi_dung": {"thuoc": [{"ten": "Symbicort", "cach_dung": "theo_lich"},
                                   {"ten": "Ventolin 100mcg", "cach_dung": "khi_can"}],
                         "huong_dan_hanh_dong": {"do": "Xịt 4 nhát, gọi 115."}}}
    text = msg.build_emergency_response(msg.plan_profile(plan))
    assert "Ventolin 100mcg" in text and "Xịt 4 nhát, gọi 115." in text and "Symbicort" not in text
    assert "Salbutamol" in msg.build_emergency_response(msg.plan_profile(None))  # mặc định


def test_hoi_them_theo_truong_thieu():
    from src.modules.assistant import messages as msg
    missing = msg.missing_screen_fields({"kho_tho": "khong", "ho": True})
    assert "kho_tho" not in missing and "kho_khe" in missing
    text = msg.ask_more_message(missing)
    assert "khò khè" in text and text.count("\n- ") <= 4


def test_handle_stream_phat_tien_trinh_roi_moi_phat_cau_tra_loi():
    o, *_ = make(Intent.KIEN_THUC_CHUNG)
    events = list(o.handle_stream(ChatTurn(None, "hỏi"), CTX))
    nodes = [v for k, v in events if k == "node"]
    assert nodes[:2] == ["l1_lookup", "classify_input"] and nodes[-1] == "finalize"
    assert "output_guard" in nodes and nodes.index("output_guard") < nodes.index("finalize")
    assert [k for k, _ in events][-1] == "reply" and sum(k == "reply" for k, _ in events) == 1
    assert events[-1][1].text == ask(make(Intent.KIEN_THUC_CHUNG)[0]).text
