"""Các node của đồ thị chat (docs/SO_DO_AGENT_FAQ_CACHE.md). Mỗi node là hàm thuần nhận state, trả phần state cập nhật.

Node nào chưa hoàn thiện thì gọi component khung (trả MISS / rỗng), không chặn luồng.
Bất biến:
- khan_cap và policy BLOCK không chạm cache hay LLM.
- L2 chỉ chạy sau classify và chỉ so entry đúng loại với intent (kiến thức chung -> ANSWER; cá nhân -> seed
  TEMPLATE / PLAN / ACTION): câu cá nhân không nhận answer chung, câu kiến thức không kích hoạt thao tác.
- generate_answer chỉ đạt tới sau retrieve thành công.
- TEMPLATE / ACTION không gọi LLM, agent không ghi DB (thẻ thao tác do bệnh nhân bấm, frontend gọi REST API).
- Mọi nhánh hội tụ về finalize (dựng ChatReply, lưu chat_messages). finalize KHÔNG ghi cache.
- canned_reply là node duy nhất trả thông điệp đã duyệt (khẩn / chính sách / fallback).
"""
from __future__ import annotations

import re
import time
from dataclasses import replace
from typing import Any, Callable

from src.modules.assistant.executors.navigate import NAVIGATE_TABS
from src.modules.assistant.orchestrator.state import ChatState, Deps
from src.modules.assistant.planning.tool_selection import select_tools
from src.modules.assistant.schemas import (
    CacheLayerUsed, ChatReply, Citation, Evidence, ExecutionPlan, ExecutionTrace, Generation, Intent, IntentResult,
    PlanCacheStatus, SafetyStatus, ToolResult,
)
from src.modules.assistant.tools.base import ToolPermissionError
from src.modules.assistant.tools.registry import UnknownToolError
from src.modules.cache.seeds import ANSWER_KINDS, PERSONAL_KINDS, SeedEntry

Node = Callable[[ChatState], dict[str, Any]]

# Whitelist thao tác bấm thẳng từ nút (action_type): trùng các mã ACTION của executors.
ACTIONS = frozenset({*NAVIGATE_TABS, "xac_nhan_uong_thuoc"})
NO_DOSE_TEXT = "Hiện không có liều thuốc nào hôm nay đang chờ bạn xác nhận."


def _events(state: ChatState, **ev: Any) -> list[dict[str, Any]]:
    return [*state.get("events", []), ev]


def _personal_intent() -> IntentResult:
    """Intent gán cho lượt vào phần B không qua classify (L1 TEMPLATE / PLAN, nút thao tác)."""
    return IntentResult(intent=Intent.CA_NHAN_KE_HOACH, personal_ref=True)


def _seed_hit(seed: SeedEntry, layer: CacheLayerUsed) -> dict:
    """Cập nhật state khi trúng seed: ANSWER trả ngay câu đã duyệt; loại khác chuyển sang phần B."""
    if seed.kind == "ANSWER":
        return {"seed": seed, "cache_layer": layer, "response_text": seed.answer,
                "citations": tuple(Citation(**c) for c in seed.citations)}
    return {"seed": seed, "cache_layer": layer}


# ---------- A12 ----------

def l1_lookup(d: Deps) -> Node:
    """① L1: khớp nguyên văn câu seed (0 LLM), đứng đầu và không qua guard: câu seed đã duyệt sạch, khớp 1-1 nên
    câu có cờ đỏ không thể khớp. ANSWER -> trả câu đã duyệt; TEMPLATE / PLAN -> phần B. ACTION không có trong L1.

    Nút thao tác gửi thẳng `action_type` (ChatTurn.action, trong whitelist) -> phần B, không qua classify.
    Riêng trường hợp này vẫn soát cờ đỏ / policy cục bộ trên text đi kèm: có tín hiệu thì bỏ action, đi classify."""
    def node(s: ChatState) -> dict:
        turn = s["turn"]
        action = getattr(turn, "action", None)
        if action in ACTIONS:
            hits, flags, _ = d.input_guard.local_signals(turn.text)
            if not (hits or flags):
                seed = (d.seed_cache.find(action, "ACTION") if d.seed_cache else None) \
                    or SeedEntry("ACTION", action, turn.text)
                return {"intent_result": _personal_intent(), "seed": seed, "cache_layer": CacheLayerUsed.BO_QUA}
        seed = d.seed_cache.exact(turn.text) if d.seed_cache is not None else None
        if seed is None:
            return {}
        ir = IntentResult(intent=Intent.KIEN_THUC_CHUNG) if seed.kind == "ANSWER" else _personal_intent()
        return {"intent_result": ir, **_seed_hit(seed, CacheLayerUsed.L1)}
    return node


def classify_input(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        return {"intent_result": d.input_guard.classify(s["turn"].text, s["ctx"]),
                "cache_layer": CacheLayerUsed.BO_QUA}
    return node


def canned_kind(ir: IntentResult | None, fallback_reason: str | None = None) -> str:
    """Loại thông điệp đã duyệt; cùng thứ tự ưu tiên với edges.after_classify."""
    if ir is None:
        return "fallback"
    if ir.intent == Intent.KHAN_CAP or ir.is_emergency:
        return "emergency"  # khẩn cấp thắng cả policy
    if ir.blocked:
        return "policy"
    if ir.degraded:
        return "fallback"
    if ir.intent == Intent.NGOAI_PHAM_VI:
        return "policy"
    return "fallback"  # lỗi ở các bước sau (planner, tool, LLM, output guard)


def canned_reply(d: Deps) -> Node:
    """Mọi phản hồi KHÔNG qua LLM: khẩn cấp, từ chối chính sách, fallback. Chỉ dùng thông điệp đã duyệt."""
    handlers = {"emergency": _emergency(d), "policy": _policy(d), "fallback": _fallback(d)}

    def node(s: ChatState) -> dict:
        return handlers[canned_kind(s.get("intent_result"), s.get("fallback_reason"))](s)
    return node


def _emergency(d: Deps) -> Node:
    """Thông điệp khẩn đã duyệt, không gọi LLM; mở hồ sơ ưu tiên KHAN."""
    def node(s: ChatState) -> dict:
        ctx = s["ctx"]
        if d.case_opener:
            d.case_opener.open(ctx, loai="canh_bao", uu_tien="KHAN", ly_do=s["turn"].text,
                               ma_tin_nhan=s.get("user_message_id"))
        return {"response_text": d.messages.emergency(ctx), "safety_status": SafetyStatus.DUOC_PHEP,
                "events": _events(s, loai="KHAN_CAP_CHAT")}
    return node


def _policy(d: Deps) -> Node:
    """Từ chối theo chính sách; POL-SELFHARM / POL-MED-STOP mở care_cases."""
    def node(s: ChatState) -> dict:
        ir = s["intent_result"]
        hits = ir.policy_hits
        # SELFHARM ưu tiên thông điệp; nếu không có hit (ngoai_pham_vi thuần) dùng POL-OOS
        primary = next((h for h in hits if h.rule_id == "POL-SELFHARM"), hits[0] if hits else None)
        rule_id = primary.rule_id if primary else "POL-OOS"
        # Một tin nhắn -> tối đa một hồ sơ (khóa idempotent chat:{ma_tin_nhan}); SELFHARM được ưu tiên.
        to_open = sorted((h for h in hits if h.mo_ho_so), key=lambda h: h.rule_id != "POL-SELFHARM")
        if to_open and d.case_opener:
            h = to_open[0]
            d.case_opener.open(s["ctx"], loai="ho_tro_cham_soc", uu_tien=h.uu_tien or "CAO",
                               ly_do=",".join(x.rule_id for x in to_open), ma_tin_nhan=s.get("user_message_id"))
        return {"response_text": d.messages.refusal(rule_id), "safety_status": SafetyStatus.BI_CHAN,
                "events": _events(s, loai="CHINH_SACH", rule_ids=[h.rule_id for h in hits] or [rule_id])}
    return node


def symptom_intake(d: Deps) -> Node:
    """A12 trích triệu chứng rồi chuyển sang A04/A06. A06 (rules tất định) quyết định vùng, không phải LLM."""
    def node(s: ChatState) -> dict:
        ex = d.input_guard.extract_symptoms(s["turn"].text, s["ctx"])
        if not ex.du_lieu:
            return {"response_text": d.messages.ask_more_symptoms(ex.missing_fields),
                    "safety_status": SafetyStatus.CAN_LAM_RO}
        if d.symptom_intake is None:  # KHUNG: chưa nối A04/A06
            return {"response_text": d.messages.ask_more_symptoms(ex.missing_fields),
                    "safety_status": SafetyStatus.CAN_LAM_RO}
        return {"response_text": d.symptom_intake.submit(s["ctx"], ex, s["turn"].text,
                                                         ma_tin_nhan=s.get("user_message_id"))}
    return node


# ---------- A16: L2 theo intent ----------

# Seed gắn với một mốc thời gian cố định (hôm nay / tuần này). Câu hỏi nêu mốc khác ("hôm qua", "tuần trước") vẫn có
# cosine 0.92-0.97 với seed (đo: docs/BAO_CAO_EVAL_NO_LLM_20261211.md), không ngưỡng nào chặn được -> kiểm tất định:
# có mốc thời gian không thuộc mốc của seed thì bỏ HIT, để planner tự chọn tool với đúng ngày.
_TIME_MARKER = re.compile(
    r"\b(hom qua|hom kia|bua qua|bua kia|hom truoc|bua truoc|tuan truoc|tuan roi|tuan nay|thang truoc|thang roi"
    r"|thang nay|ngay mai|\d+ ngay (?:truoc|qua)|\d{1,2}/\d{1,2})\b")
_SEED_TIME_ALLOWED: dict[str, frozenset[str]] = {
    "doi_chieu_thuoc_hom_nay": frozenset(),
    "thuoc_con_thieu_hom_nay": frozenset(),
    "xac_nhan_uong_thuoc": frozenset(),
    "bao_cao_tuan_thu_tuan": frozenset({"tuan nay", "7 ngay qua"}),
}


def time_shifted(text: str, code: str) -> bool:
    """True nếu câu nêu mốc thời gian khác mốc cố định của seed `code` (seed không gắn mốc -> luôn False)."""
    allowed = _SEED_TIME_ALLOWED.get(code)
    if allowed is None:
        return False
    from src.modules.cache.service import normalize
    found = {m.group(1) for m in _TIME_MARKER.finditer(normalize(text, "seed").text)}
    return bool(found - allowed)


def query_cache_lookup(d: Deps) -> Node:
    """③ L2 (cosine >= CACHE_L2_THRESHOLD) sau classify, lọc loại entry theo intent:
    kiến thức chung -> chỉ ANSWER; cá nhân -> chỉ seed TEMPLATE / PLAN / ACTION."""
    def node(s: ChatState) -> dict:
        if d.seed_cache is None or not d.seed_cache.enabled:
            return {"seed": None, "cache_layer": CacheLayerUsed.BO_QUA}  # cache tắt -> luồng cũ (retrieve)
        ir = s["intent_result"]
        kinds = PERSONAL_KINDS if ir.intent == Intent.CA_NHAN_KE_HOACH else ANSWER_KINDS
        found = d.seed_cache.semantic(s["turn"].text, kinds)
        if found is None:
            return {"seed": None, "cache_layer": CacheLayerUsed.MISS}
        seed, _score = found
        if time_shifted(s["turn"].text, seed.code):
            return {"seed": None, "cache_layer": CacheLayerUsed.MISS}
        return _seed_hit(seed, CacheLayerUsed.L2)
    return node


# ---------- phần B: TEMPLATE / ACTION (executors, 0 LLM, không ghi DB) ----------

def _action_card(code: str, data: dict, ctx) -> tuple[str, dict]:
    """Thẻ thao tác có cấu trúc. Agent không gọi API: frontend gọi khi bệnh nhân bấm, kèm idempotency_key."""
    if code in NAVIGATE_TABS:  # mở trang vô hại: frontend tự mở (auto), nút để mở lại
        from src.modules.assistant.planning.web_actions import navigate_card
        return navigate_card(data["tab"])
    items = list(data.get("items") or [])
    card = {"type": "xac_nhan_uong_thuoc", "code": code, "ngay": data.get("ngay"), "items": items,
            "method": "POST", "endpoint": f"/episodes/{ctx.ma_dot}/medications", "label": "Xác nhận đã dùng"}
    return "", card


def run_task(d: Deps) -> Node:
    """Chạy executor theo mã task (registry.execute). TEMPLATE -> văn bản điền mẫu, tới thẳng finalize;
    ACTION -> thẻ thao tác. Thiếu đợt / kế hoạch, tool lỗi, mã lạ -> fallback_reason (canned_reply)."""
    def node(s: ChatState) -> dict:
        seed, ctx = s["seed"], s["ctx"]
        if ctx.ma_dot is None:
            return {"fallback_reason": "EXECUTOR:no_episode"}
        try:
            r = d.run_task(seed.code, ctx, ctx.ma_dot, d.clock())
        except Exception as e:  # executor đã tự bắt lỗi; đây chỉ là lưới an toàn
            return {"fallback_reason": f"EXECUTOR:{type(e).__name__}"}
        if not r.ok:
            return {"fallback_reason": f"EXECUTOR:{r.fallback_reason}",
                    **({"events": _events(s, loai="TU_CHOI_QUYEN", detail=seed.code)}
                       if r.fallback_reason == "permission" else {})}
        if r.kind == "ACTION":
            text, card = _action_card(seed.code, r.data, ctx)
            if card["type"] == "xac_nhan_uong_thuoc" and not card["items"]:
                text = NO_DOSE_TEXT
            return {"response_text": text or r.text, "action_card": card, "citations": (),
                    "safety_status": SafetyStatus.DUOC_PHEP}
        # TEMPLATE: code điền số liệu vào khung có sẵn, 0 LLM -> không qua output_guard, trả thẳng.
        cits = tuple(Citation(ref_id=e.ref_id, kind=e.kind, snippet=e.text[:160]) for e in r.evidence)
        return {"response_text": r.text, "citations": cits, "safety_status": SafetyStatus.DUOC_PHEP}
    return node


# ---------- PLAN + câu cá nhân ngoài danh sách: tool chỉ-đọc -> LLM soạn câu -> output_guard đầy đủ ----------

# Allowlist chỉ-đọc cho phần B và planner: không tool ghi, không action, không search_knowledge.
READ_ONLY_TOOLS = ("get_active_plan", "get_medication_logs", "get_episode_info", "get_checkin_history")
# PLAN seed: tool cố định theo docs/DANH_SACH_CAU_CACHE.md (không cần planner LLM).
PLAN_TOOLS = {
    "bao_cao_tuan_thu_tuan": ("get_active_plan", "get_medication_logs"),
    "tom_tat_tai_kham": ("get_active_plan", "get_episode_info"),
    "chuan_bi_tai_kham": ("get_episode_info", "get_medication_logs"),
    "huong_dan_dung_thuoc": ("get_active_plan",),
}


WEEKLY_PLANS = {"bao_cao_tuan_thu_tuan"}  # seed PLAN về tuân thủ tuần này: tra log từ thứ Hai đến hôm nay


def _week(d: Deps):
    from datetime import timedelta

    from src.modules.assistant.executors.medication import local_now
    today = local_now(d.clock()).date()
    return today - timedelta(days=today.weekday()), today


def _plan_args(code: str, tool: str, d: Deps) -> dict:
    if code in WEEKLY_PLANS and tool == "get_medication_logs":
        start, end = _week(d)
        return {"from_date": start.isoformat(), "to_date": end.isoformat()}
    return {}


def _read_only(d: Deps):
    """Registry tool chỉ-đọc: d.planner_tools nếu có, không thì lọc từ d.registry."""
    from src.modules.assistant.tools.registry import ToolRegistry
    if d.planner_tools is not None:
        reg = d.planner_tools
    else:
        reg = ToolRegistry([d.registry.get(n) for n in READ_ONLY_TOOLS if d.registry.has(n)])
    return ToolRegistry([reg.get(n) for n in READ_ONLY_TOOLS if reg.has(n)])


def _vn_time(v) -> str:
    """Mốc giờ (DB trả UTC) -> "09:00 ngày 26/12/2026" giờ Việt Nam; chỉ có ngày -> "26/12/2026"."""
    from datetime import date, datetime

    from src.modules.assistant.executors.medication import local_now
    if isinstance(v, str):
        v = date.fromisoformat(v) if len(v) == 10 else datetime.fromisoformat(v)
    if not isinstance(v, datetime):
        return v.strftime("%d/%m/%Y")
    return (local_now(v) if v.tzinfo else v).strftime("%H:%M ngày %d/%m/%Y")


def _data_text(r: ToolResult) -> str:
    """Dữ liệu tool không kèm Evidence (log thuốc, thông tin đợt) -> câu nguồn để LLM trích và Guard đối chiếu."""
    data = r.data
    if r.tool == "get_medication_logs" and isinstance(data, list):
        if not data:
            return "Không có ghi nhận dùng thuốc nào trong khoảng đã tra."
        return "\n".join(
            f"Thuốc {x.get('med_key')} ngày {x.get('ngay_du_kien') or ''} lúc {x.get('gio_du_kien') or ''}: "
            + (f"đã ghi nhận dùng lúc {_vn_time(x['dung_thuc_te_luc'])}." if x.get("dung_thuc_te_luc") else "chưa ghi nhận dùng.")
            for x in data)
    if r.tool == "get_episode_info" and isinstance(data, dict):
        labels = {"trang_thai": "Trạng thái đợt", "bat_dau_luc": "Bắt đầu theo dõi", "tai_kham_luc": "Lịch tái khám", "noi_tai_kham": "Nơi tái khám",
                  "ghi_chu_tai_kham": "Ghi chú tái khám", "ket_thuc_du_kien": "Dự kiến kết thúc theo dõi"}
        times = ("bat_dau_luc", "tai_kham_luc", "ket_thuc_du_kien")
        return "\n".join(f"{v}: {_vn_time(data[k]) if k in times else data[k]}."
                         for k, v in labels.items() if data.get(k) not in (None, ""))
    return ""


def plan_tools(d: Deps) -> Node:
    """Chọn và chạy tool chỉ-đọc cho câu cá nhân cần LLM soạn câu.

    - PLAN seed (L1 / L2): tool cố định theo PLAN_TOOLS.
    - Câu cá nhân L2 MISS: agent tự chọn tool bằng Planner (LLM, tối đa 3 bước, chỉ trong allowlist chỉ-đọc;
      ma_dot luôn lấy từ ctx). Planner lỗi / không bước hợp lệ -> rule_plan. Bước ngoài allowlist bị bỏ.
      Trả lời (hoặc canned_reply khi lỗi) luôn kèm menu nút gợi ý.
    Sau đó generate_answer (gateway mặc định) -> output_guard đầy đủ (giữ OUT-GROUNDING)."""
    from src.modules.assistant.planning.executor import PlanExecutor
    from src.modules.assistant.planning.planner import MAX_STEPS, Planner
    from src.modules.assistant.schemas import PlanStep

    def node(s: ChatState) -> dict:
        seed, ctx, text = s.get("seed"), s["ctx"], s["turn"].text
        reg = _read_only(d)
        allowed = [t.name for t in reg.specs()]
        out: dict[str, Any] = {}
        if seed is not None and seed.kind == "PLAN" and seed.code in PLAN_TOOLS:
            names = [n for n in PLAN_TOOLS[seed.code] if n in allowed]
            steps = tuple(PlanStep(n, {"ma_dot": str(ctx.ma_dot), **_plan_args(seed.code, n, d)})
                          for n in names) if ctx.ma_dot else ()
            plan_ = ExecutionPlan(steps=steps, source="RULE")
            used_llm = False
        elif d.agent is not None:
            return _run_agent(d, s, out)
        else:
            if d.seed_cache is not None:
                out["suggestions"] = tuple(d.seed_cache.menu())
            planner = d.planner or Planner(None)
            from src.modules.assistant.executors.medication import local_now
            plan_ = planner.plan(text, Intent.CA_NHAN_KE_HOACH, ctx, reg.specs(),
                                 today=local_now(d.clock()).date().isoformat())
            used_llm = bool(getattr(planner, "last_used_llm", False))
            steps, seen = [], set()
            for st in plan_.steps:  # lưới an toàn: bỏ bước ngoài allowlist / trùng, ép ma_dot từ ctx
                if st.tool not in allowed or st.tool in seen or len(steps) >= MAX_STEPS:
                    continue
                seen.add(st.tool)
                steps.append(PlanStep(st.tool, {**st.args, "ma_dot": str(ctx.ma_dot)} if ctx.ma_dot else dict(st.args)))
            plan_ = ExecutionPlan(steps=tuple(steps), source=plan_.source)
        out["planner"] = {"used_llm": used_llm, "tools": [st.tool for st in plan_.steps],
                          "source": "PLAN_SEED" if seed is not None else "PLANNER"}
        if ctx.ma_dot is None or not plan_.steps:
            return {**out, "plan": plan_, "trace": None, "fallback_reason": "không có tool phù hợp"}
        try:
            trace = PlanExecutor(reg).execute(plan_, ctx)
        except ToolPermissionError as e:
            return {**out, "plan": plan_, "trace": None, "fallback_reason": "TU_CHOI_QUYEN",
                    "events": _events(s, loai="TU_CHOI_QUYEN", detail=str(e))}
        except Exception as e:  # tham số không hợp lệ / tool ngoài allowlist
            return {**out, "plan": plan_, "trace": None, "fallback_reason": f"tool lỗi: {type(e).__name__}"}
        if not trace.ok:
            return {**out, "plan": plan_, "trace": trace, "fallback_reason": "tool lỗi"}
        if any(r.tool == "get_active_plan" and r.data is None and not r.evidence for r in trace.results):
            return {**out, "plan": plan_, "trace": trace, "fallback_reason": "EXECUTOR:no_plan"}
        results = []
        week = _week(d) if seed is not None and seed.code in WEEKLY_PLANS else None
        plan_data = next((r.data for r in trace.results if r.tool == "get_active_plan"), None)
        for r in trace.results:
            if week and r.tool == "get_medication_logs":  # số liệu tuần do code tính, LLM chỉ chép
                from src.modules.assistant.planning.agent import adherence_text
                if t := adherence_text(plan_data, r.data or [], week[0], week[1], d.clock()):
                    r = ToolResult(r.tool, ok=True, data=r.data, evidence=(Evidence("ke_hoach", r.tool, t, ""),))
            if not r.evidence and (t := _data_text(r)):
                r = ToolResult(r.tool, ok=True, data=r.data, evidence=(Evidence("ke_hoach", r.tool, t, ""),))
            results.append(r)
        trace = ExecutionTrace(plan=plan_, results=tuple(results))
        if not trace.evidence:
            return {**out, "plan": plan_, "trace": trace, "fallback_reason": "NO_EVIDENCE"}
        return {**out, "plan": plan_, "trace": trace}
    return node


def _web_action_reply(d: Deps, action, ctx) -> dict:
    """Thao tác web agent đề xuất (đã qua schema) -> câu trả lời viết sẵn + thẻ. Không gọi API ghi, không qua LLM.
    Xác nhận uống thuốc: liều do executor tính từ kế hoạch như seed ACTION; lỗi -> canned_reply."""
    from src.modules.assistant.planning import web_actions

    if action.loai == "mo_trang":
        text, card = web_actions.navigate_card(action.tab)
    elif action.loai == "dien_checkin":
        text, card = web_actions.checkin_card(action)
    else:
        try:
            r = d.run_task("xac_nhan_uong_thuoc", ctx, ctx.ma_dot, d.clock())
        except Exception as e:
            return {"fallback_reason": f"EXECUTOR:{type(e).__name__}"}
        if not r.ok:
            return {"fallback_reason": f"EXECUTOR:{r.fallback_reason}"}
        text, card = _action_card("xac_nhan_uong_thuoc", r.data, ctx)
        text = text or r.text or ""
        if not card["items"]:
            text = NO_DOSE_TEXT
    return {"response_text": text, "action_card": card, "citations": (), "suggestions": (),
            "safety_status": SafetyStatus.DUOC_PHEP}


def _run_agent(d: Deps, s: ChatState, out: dict) -> dict:
    """Câu cá nhân L2 MISS qua agent loop: LLM quyết định -> tool -> quan sát -> quyết định tiếp (planning/agent.py).
    Agent soạn luôn câu trả lời (không qua generate_answer); output_guard đầy đủ đối chiếu với câu quan sát.
    Mọi điểm dừng khác 'answer' -> canned_reply; luôn kèm menu nút gợi ý."""
    from src.modules.assistant.schemas import PlanStep

    ctx = s["ctx"]
    if d.seed_cache is not None:
        out["suggestions"] = tuple(d.seed_cache.menu())
    if ctx.ma_dot is None:
        return {**out, "trace": None, "fallback_reason": "không có đợt theo dõi"}
    r = d.agent.run(s["turn"].text, ctx, _read_only(d), d.clock())
    plan_ = ExecutionPlan(steps=tuple(PlanStep(o.tool, dict(o.args)) for o in r.observations
                                      if o.status in ("ok", "no_data")), source="PLANNER")
    out["planner"] = {"used_llm": True, "mode": "agent_loop", "tools": r.tools_used, "source": "AGENT",
                      "stop_reason": r.stop_reason, "llm_calls": r.llm_calls, "tool_calls": r.tool_calls,
                      "rounds": r.rounds}
    if r.stop_reason == "forbidden":
        return {**out, "plan": plan_, "trace": None, "fallback_reason": "TU_CHOI_QUYEN",
                "events": _events(s, loai="TU_CHOI_QUYEN", detail="agent")}
    if r.stop_reason == "action":
        return {**out, **_web_action_reply(d, r.action, ctx), "plan": plan_, "trace": None}
    if r.stop_reason != "answer":
        return {**out, "plan": plan_, "trace": None, "fallback_reason": f"AGENT:{r.stop_reason}"}
    trace = ExecutionTrace(plan=plan_, results=tuple(r.results))
    return {**out, "plan": plan_, "trace": trace, "generation": Generation(text=r.answer, model="agent")}


# ---------- lấy bằng chứng (v1: chọn tool theo luật) ----------

def retrieve(d: Deps) -> Node:
    """Chọn tool theo intent (planning/tool_selection.py) rồi chạy. Không gọi LLM."""
    def node(s: ChatState) -> dict:
        plan_ = select_tools(s["turn"].text, s["intent_result"], s["ctx"], [t.name for t in d.registry.specs()])
        if not plan_.steps:
            return {"plan": plan_, "trace": None, "fallback_reason": "không có tool phù hợp"}
        try:
            trace = d.executor.execute(plan_, s["ctx"])
        except UnknownToolError as e:
            return {"plan": plan_, "trace": None, "fallback_reason": f"tool ngoài allowlist: {e}"}
        except ToolPermissionError as e:
            return {"plan": plan_, "trace": None, "fallback_reason": "TU_CHOI_QUYEN",
                    "events": _events(s, loai="TU_CHOI_QUYEN", detail=str(e))}
        except ValueError as e:  # args không hợp lệ
            return {"plan": plan_, "trace": None, "fallback_reason": f"tham số không hợp lệ: {e}"}
        if not trace.ok:
            return {"plan": plan_, "trace": trace, "fallback_reason": "tool lỗi"}
        if not trace.evidence:
            return {"plan": plan_, "trace": trace, "fallback_reason": "NO_EVIDENCE"}
        return {"plan": plan_, "trace": trace}
    return node


# ---------- A14 / A15 ----------

def sandwich(items: list) -> list:
    """Sắp kiểu kẹp bánh mì (như LangChain LongContextReorder) cho danh sách đã xếp hạng tốt -> kém:
    hạng 1 ở đầu, hạng 2 ở cuối, hạng kém nhất ở giữa (5 đoạn: [1, 3, 5, 4, 2]).
    Giảm hiệu ứng lost in the middle: LLM chú ý đầu/cuối ngữ cảnh hơn phần giữa."""
    head, tail = [], []
    for i, x in enumerate(items):
        (head if i % 2 == 0 else tail).append(x)
    return head + tail[::-1]


def order_evidence(evidence) -> list:
    """Thứ tự đưa bằng chứng vào prompt A14: kế hoạch cá nhân giữ ở đầu (giữ nguyên thứ tự),
    đoạn tài liệu (đã xếp theo điểm rerank) sắp kiểu kẹp bánh mì."""
    plans = [e for e in evidence if e.kind == "ke_hoach"]
    docs = [e for e in evidence if e.kind != "ke_hoach"]
    return plans + sandwich(docs)


def _default_prompt(text: str, trace: ExecutionTrace) -> str:
    """Prompt A14 dùng answer.md (chỉ nội dung; trích dẫn do OutputGuard tính và frontend hiện) và cô lập dữ liệu
    bằng thẻ XML (prompts.build_grounded_prompt). Đoạn tài liệu sắp kiểu kẹp bánh mì (order_evidence)."""
    from src.modules.assistant.guards.output_guard import PLAN_CITATION
    from src.modules.assistant.prompts import build_grounded_prompt

    blocks = [f"[Nguồn: {PLAN_CITATION if e.kind == 'ke_hoach' else e.ref_id}]\n{e.text}"
              for e in order_evidence(trace.evidence)]
    prompt, _ = build_grounded_prompt("\n\n".join(blocks), text)
    return prompt


def generate_answer(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        build = d.answer_prompt or _default_prompt
        try:
            gen = d.gateway.generate(build(s["turn"].text, s["trace"]))
        except Exception as e:  # timeout / provider lỗi
            return {"generation": None, "fallback_reason": f"LLM lỗi: {type(e).__name__}"}
        return {"generation": gen}
    return node


def with_document_meta(d: Deps, cits) -> tuple[Citation, ...]:
    """Bổ sung document_tag / document_name / pdf_page (tra bảng chunk) cho trích dẫn tài liệu còn thiếu.
    Dùng chung cho mọi nhánh (RAG, seed cache). Lỗi tra cứu -> giữ nguyên, frontend tự tách từ ref_id."""
    cits = tuple(cits or ())
    ids = [c.ref_id for c in cits if c.kind == "tai_lieu" and not c.document_tag]
    if d.citation_meta is None or not ids:
        return cits
    try:
        meta = d.citation_meta(ids) or {}
    except Exception:
        return cits
    return tuple(replace(c, **meta[c.ref_id]) if c.ref_id in meta and not c.document_tag else c for c in cits)


def output_guard(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        evidence = s["trace"].evidence
        g = d.output_guard.check(s["generation"].text, evidence)
        if not g.passed:
            return {"guard": g, "fallback_reason": "OUTPUT_GUARD:" + ",".join(g.rule_ids)}
        used = set(g.used_ref_ids)
        cited = [e for e in evidence if e.ref_id in used] or list(evidence)  # chỉ tài liệu thực sự dùng
        cits = tuple(Citation(ref_id=e.ref_id, kind=e.kind, snippet=e.text[:160]) for e in cited)
        return {"guard": g, "response_text": g.rewritten_text or s["generation"].text, "citations": cits,
                "answer_ok": True}
    return node



def _fallback(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        return {"response_text": d.messages.fallback(), "citations": (), "safety_status": SafetyStatus.LOI_KIEM_TRA,
                "events": _events(s, loai="FALLBACK", reason=s.get("fallback_reason"))}
    return node


# ---------- kết thúc ----------

def finalize(d: Deps) -> Node:
    """Dựng ChatReply, lưu lượt chat. KHÔNG ghi cache: cache chỉ chứa nội dung seed đã duyệt."""
    def node(s: ChatState) -> dict:
        ir = s.get("intent_result")
        g = s.get("guard")
        reply = ChatReply(
            text=s.get("response_text") or d.messages.fallback(),
            intent=ir.intent if ir else None,
            citations=with_document_meta(d, s.get("citations")),
            cache_layer=s.get("cache_layer", CacheLayerUsed.BO_QUA),
            plan_cache=PlanCacheStatus.BO_QUA,  # Plan Cache: hướng phát triển, v1 không dùng
            guard_result={
                "policy_hits": [h.rule_id for h in ir.policy_hits] if ir else [],
                "personal_ref": bool(ir and ir.personal_ref),
                "red_flags": list(ir.red_flags) if ir else [],
                "classifier_degraded": bool(ir and ir.degraded),
                "output": None if g is None else {"passed": g.passed, "rule_ids": list(g.rule_ids)},
                "fallback_reason": s.get("fallback_reason"),
                **({"planner": s["planner"]} if s.get("planner") else {}),
                **({"seed": {"kind": s["seed"].kind, "code": s["seed"].code}} if s.get("seed") else {}),
            },
            safety_status=s.get("safety_status") or (ir.safety_status if ir else SafetyStatus.DUOC_PHEP),
            latency_ms=int((time.perf_counter() - s["started_at"]) * 1000),
            suggestions=tuple(s.get("suggestions") or ()),
            action_card=s.get("action_card") if not s.get("fallback_reason") else None,
        )
        if d.store is not None:
            try:
                d.store.save_reply(s["ctx"], s["turn"], reply)
            except Exception:
                pass  # TODO: log; không làm mất câu trả lời đã có
        return {"reply": reply}
    return node
