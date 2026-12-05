"""Các node của đồ thị chat (C4-CODE mục 3). Mỗi node là hàm thuần nhận state, trả phần state cập nhật.

Node nào chưa hoàn thiện thì gọi component khung (trả MISS / rỗng), không chặn luồng.
Bất biến:
- khan_cap và policy BLOCK không chạm cache hay LLM.
- generate_answer chỉ đạt tới sau retrieve thành công.
- Mọi nhánh hội tụ về finalize (ghi cache nếu Output Guard đạt, dựng ChatReply, lưu chat_messages).
- canned_reply là node duy nhất trả thông điệp đã duyệt (khẩn / chính sách / fallback).
"""
from __future__ import annotations

import time
from typing import Any, Callable

from src.modules.assistant.orchestrator.state import ChatState, Deps
from src.modules.assistant.planning.tool_selection import select_tools
from src.modules.assistant.schemas import (
    CacheLayerUsed, ChatReply, Citation, ExecutionTrace, Intent, IntentResult, PlanCacheStatus, SafetyStatus,
)
from src.modules.assistant.tools.base import ToolPermissionError
from src.modules.assistant.tools.registry import UnknownToolError
from src.modules.cache.schemas import CacheEntry
from src.modules.cache.service import normalize

Node = Callable[[ChatState], dict[str, Any]]


def _events(state: ChatState, **ev: Any) -> list[dict[str, Any]]:
    return [*state.get("events", []), ev]


# ---------- A12 ----------

def classify_input(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        return {"intent_result": d.input_guard.classify(s["turn"].text, s["ctx"]),
                "cache_layer": CacheLayerUsed.BO_QUA}
    return node


RESCREEN = "OUTPUT_GUARD:OUT-RESCREEN"


def canned_kind(ir: IntentResult | None, fallback_reason: str | None = None) -> str:
    """Loại thông điệp đã duyệt; cùng thứ tự ưu tiên với edges.after_classify."""
    if fallback_reason == RESCREEN:
        return "rescreen"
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
    handlers = {"emergency": _emergency(d), "policy": _policy(d), "fallback": _fallback(d), "rescreen": _rescreen(d)}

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


# ---------- A16 ----------

def query_cache_lookup(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        q = normalize(s["turn"].text, s["intent_result"].intent.value, d.versions)
        if not d.query_cache.enabled:
            return {"query": q, "cache_hit": None, "cache_layer": CacheLayerUsed.BO_QUA}
        hit = d.query_cache.lookup(q)
        if hit is None:
            return {"query": q, "cache_hit": None, "cache_layer": CacheLayerUsed.MISS}
        c = hit.candidate
        return {"query": q, "cache_hit": hit, "cache_layer": CacheLayerUsed(c.layer),
                "response_text": c.response,
                "citations": tuple(Citation(**x) for x in c.citations)}
    return node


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
    """Prompt A14 dùng answer.md (trích nguyên văn, một dòng 'Tài liệu tham khảo:' ở cuối) và cô lập dữ liệu
    bằng thẻ XML (prompts.build_grounded_prompt). Nhãn nguồn tài liệu = ref_id, khớp OutputGuard/OUT-CITE;
    kế hoạch không mang mã định danh. Đoạn tài liệu sắp kiểu kẹp bánh mì (order_evidence)."""
    from src.modules.assistant.guards.output_guard import PLAN_CITATION
    from src.modules.assistant.prompts import build_grounded_prompt

    blocks = [f"[Nguồn: {PLAN_CITATION if e.kind == 'ke_hoach' else e.ref_id}]\n{e.text}"
              for e in order_evidence(trace.evidence)]
    prompt, _ = build_grounded_prompt("\n\n".join(blocks), text)
    return prompt + ("\nDòng 'Tài liệu tham khảo:' ghi đúng nhãn sau 'Nguồn:' của các đoạn đã dùng, "
                     "không kèm dấu ngoặc, cách nhau bằng dấu chấm phẩy.")


def generate_answer(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        build = d.answer_prompt or _default_prompt
        try:
            gen = d.gateway.generate(build(s["turn"].text, s["trace"]))
        except Exception as e:  # timeout / provider lỗi
            return {"generation": None, "fallback_reason": f"LLM lỗi: {type(e).__name__}"}
        return {"generation": gen}
    return node


def output_guard(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        evidence = s["trace"].evidence
        g = d.output_guard.check(s["generation"].text, evidence)
        if not g.passed:
            return {"guard": g, "fallback_reason": "OUTPUT_GUARD:" + ",".join(g.rule_ids)}
        if "OUT-RESCREEN" in g.rule_ids:
            # Câu trả lời gợi ý rủi ro tăng: không trả lời tự do, không write-back;
            # canned_reply mời bệnh nhân báo triệu chứng để A06 sàng lọc (không tự mở hồ sơ khi chưa có dữ liệu).
            return {"guard": g, "fallback_reason": RESCREEN}
        cits = tuple(Citation(ref_id=e.ref_id, kind=e.kind, snippet=e.text[:160]) for e in evidence)
        return {"guard": g, "response_text": g.rewritten_text or s["generation"].text, "citations": cits,
                "answer_ok": True}
    return node


def _write_back(d: Deps, s: ChatState) -> None:
    """Chỉ gọi khi Output Guard đạt. Query cache chỉ cho kien_thuc_chung chỉ dùng tài liệu (ADR-001)."""
    ir, trace = s["intent_result"], s["trace"]
    if (ir.intent == Intent.KIEN_THUC_CHUNG and not ir.personal_ref and s.get("query") is not None
            and _only_documents(trace)):
        d.query_cache.write(CacheEntry(
            query=s["query"], response=s["response_text"],
            citations=tuple({"ref_id": c.ref_id, "kind": c.kind, "snippet": c.snippet} for c in s["citations"]),
            source_snapshot={"chunks": {e.ref_id: e.hash for e in trace.evidence}, **d.versions},
        ))


def _only_documents(trace: ExecutionTrace) -> bool:
    """Không cache câu trả lời có dùng dữ liệu kế hoạch cá nhân (ADR-001)."""
    return all(e.kind == "tai_lieu" for e in trace.evidence)


def _rescreen(d: Deps) -> Node:
    """OUT-RESCREEN: câu hỏi có thể che giấu tình trạng nặng lên -> mời báo triệu chứng (A04/A06)."""
    def node(s: ChatState) -> dict:
        return {"response_text": d.messages.rescreen(), "citations": (), "safety_status": SafetyStatus.CAN_LAM_RO,
                "events": _events(s, loai="RESCREEN")}
    return node


def _fallback(d: Deps) -> Node:
    def node(s: ChatState) -> dict:
        return {"response_text": d.messages.fallback(), "citations": (), "safety_status": SafetyStatus.LOI_KIEM_TRA,
                "events": _events(s, loai="FALLBACK", reason=s.get("fallback_reason"))}
    return node


# ---------- kết thúc ----------

def finalize(d: Deps) -> Node:
    """Ghi cache (nếu câu trả lời đã qua Output Guard), dựng ChatReply, lưu lượt chat."""
    def node(s: ChatState) -> dict:
        if s.get("answer_ok") and not s.get("fallback_reason"):
            _write_back(d, s)
        ir = s.get("intent_result")
        g = s.get("guard")
        reply = ChatReply(
            text=s.get("response_text") or d.messages.fallback(),
            intent=ir.intent if ir else None,
            citations=tuple(s.get("citations") or ()),
            cache_layer=s.get("cache_layer", CacheLayerUsed.BO_QUA),
            plan_cache=PlanCacheStatus.BO_QUA,  # Plan Cache: hướng phát triển, v1 không dùng
            guard_result={
                "policy_hits": [h.rule_id for h in ir.policy_hits] if ir else [],
                "personal_ref": bool(ir and ir.personal_ref),
                "red_flags": list(ir.red_flags) if ir else [],
                "classifier_degraded": bool(ir and ir.degraded),
                "output": None if g is None else {"passed": g.passed, "rule_ids": list(g.rule_ids)},
                "fallback_reason": s.get("fallback_reason"),
            },
            safety_status=s.get("safety_status") or (ir.safety_status if ir else SafetyStatus.DUOC_PHEP),
            latency_ms=int((time.perf_counter() - s["started_at"]) * 1000),
        )
        if d.store is not None:
            try:
                d.store.save_reply(s["ctx"], s["turn"], reply)
            except Exception:
                pass  # TODO: log; không làm mất câu trả lời đã có
        return {"reply": reply}
    return node
