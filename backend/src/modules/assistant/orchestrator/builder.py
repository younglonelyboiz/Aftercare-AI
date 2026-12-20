"""Dựng LangGraph StateGraph cho A09 theo docs/SO_DO_AGENT_FAQ_CACHE.md. 11 node.

Hai kiểu đường đi:
- Đường cố định cho câu phổ biến: seed đã duyệt trong L1 (khớp nguyên văn) / L2 (ngữ nghĩa) ánh xạ thẳng tới câu
  trả lời (ANSWER) hoặc mã task (TEMPLATE / PLAN / ACTION), không để LLM chọn thao tác.
- Agent tự chọn tool: câu cá nhân ngoài danh sách seed -> Planner (LLM) chọn tối đa 3 tool CHỈ-ĐỌC trong allowlist
  (get_active_plan, get_medication_logs, get_episode_info), ma_dot lấy từ phiên; AGENT_MODE=loop: agent loop (planning/agent.py); lỗi -> canned_reply + menu.

    START → l1_lookup ① khớp nguyên văn seed (0 LLM, không qua guard; ACTION không có trong L1)
      ├─ ANSWER ───────────────────────────────────────────────── trả câu đã duyệt ──┐
      ├─ TEMPLATE / nút action_type ─→ run_task                                      │
      ├─ PLAN ───────────────────────→ plan_tools                                    │
      └─ MISS → classify_input ② (LLM + cờ đỏ, giữ nguyên)                           │
           ├─ khẩn / chặn / ngoài phạm vi / lỗi → canned_reply ──────────────────────┤
           ├─ bao_trieu_chung → symptom_intake ──────────────────────────────────────┤
           ├─ kien_thuc_chung có chỉ dấu cá nhân → retrieve (RAG + kế hoạch, như cũ)  │
           └─ kien_thuc_chung / ca_nhan_ke_hoach → query_cache_lookup ③ L2 cosine ≥ 0.82,
                chỉ so entry đúng loại: kiến thức chung → ANSWER; cá nhân → TEMPLATE / PLAN / ACTION
                ├─ HIT ANSWER ───────────────────────────────────────────────────────┤
                ├─ HIT TEMPLATE / ACTION → run_task ; HIT PLAN → plan_tools          │
                ├─ MISS kiến thức chung → retrieve → generate_answer → output_guard ─┤
                └─ MISS cá nhân → plan_tools (Planner chọn tool chỉ-đọc, kèm menu nút gợi ý)
    run_task (executors, 0 LLM): TEMPLATE → văn bản điền mẫu ; ACTION → thẻ thao tác (cả hai tới thẳng finalize) ─┤
    plan_tools → generate_answer (LLM soạn câu từ dữ liệu tool) → output_guard đầy đủ (giữ OUT-GROUNDING) ─┤
    (lỗi executor / thiếu kế hoạch / tool / LLM / guard không đạt) → canned_reply ────────────────────────┤
                                 finalize (lưu chat, KHÔNG ghi cache) → END

Seed cache tắt (CACHE_ENABLED=false): L1 / L2 luôn MISS, câu cá nhân đi retrieve như luồng cũ.
Agent không ghi DB: thẻ thao tác chỉ được thực hiện khi bệnh nhân bấm (frontend gọi REST API kèm idempotency_key).
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from src.modules.assistant.orchestrator import edges, nodes
from src.modules.assistant.orchestrator.state import ChatState, Deps

C = edges.CANNED
NODES = [
    "l1_lookup", "classify_input", C, "symptom_intake", "query_cache_lookup", "run_task", "plan_tools",
    "retrieve", "generate_answer", "output_guard", "finalize",
]


def build_chat_graph(d: Deps):
    g = StateGraph(ChatState)
    for name in NODES:
        g.add_node(name, getattr(nodes, name)(d))

    g.add_edge(START, "l1_lookup")
    g.add_conditional_edges("l1_lookup", edges.after_l1, ["finalize", "run_task", "plan_tools", "classify_input"])
    g.add_conditional_edges("classify_input", edges.after_classify,
                            [C, "symptom_intake", "query_cache_lookup", "retrieve"])
    g.add_conditional_edges("query_cache_lookup", edges.after_query_cache,
                            ["finalize", "run_task", "plan_tools", "retrieve"])
    g.add_conditional_edges("run_task", edges.after_run_task, ["finalize", C])
    g.add_conditional_edges("plan_tools", edges.after_plan_tools, ["generate_answer", "output_guard", "finalize", C])
    g.add_conditional_edges("retrieve", edges.after_retrieve, ["generate_answer", C])
    g.add_conditional_edges("generate_answer", edges.after_generate, ["output_guard", C])
    g.add_conditional_edges("output_guard", edges.after_output_guard, ["finalize", C])

    for terminal in [C, "symptom_intake"]:
        g.add_edge(terminal, "finalize")
    g.add_edge("finalize", END)
    return g.compile()
