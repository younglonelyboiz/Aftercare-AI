"""Dựng LangGraph StateGraph cho A09 (C4-CODE mục 3).

    START → classify_input
      ├─ khan_cap            → emergency_response ───────────────┐
      ├─ policy BLOCK / OOS  → policy_response ──────────────────┤
      ├─ bao_trieu_chung     → symptom_intake ─────────────────── ┤
      ├─ kien_thuc_chung     → query_cache_lookup ─ HIT ─────────┤
      │                          └─ MISS ─┐                      │
      └─ ca_nhan_ke_hoach    → plan_cache_match ─ HIT ┐          │
                                  └─ MISS → plan ─────┤          │
                               execute_plan ←─────────┘          │
                                  → generate_answer → output_guard
                                       → write_back ─────────────┤
                    (lỗi bất kỳ bước nào) → fallback ────────────┤
                                                       finalize → END
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from src.modules.assistant.orchestrator import edges, nodes
from src.modules.assistant.orchestrator.state import ChatState, Deps

NODES = [
    "classify_input", "emergency_response", "policy_response", "symptom_intake",
    "query_cache_lookup", "plan_cache_match", "plan", "execute_plan", "generate_answer",
    "output_guard", "write_back", "fallback", "finalize",
]


def build_chat_graph(d: Deps):
    g = StateGraph(ChatState)
    for name in NODES:
        g.add_node(name, getattr(nodes, name)(d))

    g.add_edge(START, "classify_input")
    g.add_conditional_edges("classify_input", edges.after_classify,
                            ["emergency_response", "policy_response", "symptom_intake",
                             "query_cache_lookup", "plan_cache_match", "fallback"])
    g.add_conditional_edges("query_cache_lookup", edges.after_query_cache, ["finalize", "plan_cache_match"])
    g.add_conditional_edges("plan_cache_match", edges.after_plan_cache, ["execute_plan", "plan"])
    g.add_conditional_edges("plan", edges.after_plan, ["execute_plan", "fallback"])
    g.add_conditional_edges("execute_plan", edges.after_execute, ["generate_answer", "fallback"])
    g.add_conditional_edges("generate_answer", edges.after_generate, ["output_guard", "fallback"])
    g.add_conditional_edges("output_guard", edges.after_output_guard, ["write_back", "fallback"])

    for terminal in ["emergency_response", "policy_response", "symptom_intake", "write_back", "fallback"]:
        g.add_edge(terminal, "finalize")
    g.add_edge("finalize", END)
    return g.compile()
