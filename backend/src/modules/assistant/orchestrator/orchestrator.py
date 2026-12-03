"""A09 — ChatOrchestrator: điểm vào một lượt chat, chạy đồ thị trong graph/builder.py."""
from __future__ import annotations

import time

from src.core.security import AuthContext
from src.modules.assistant.orchestrator.builder import build_chat_graph
from src.modules.assistant.orchestrator.state import Deps
from src.modules.assistant.schemas import ChatReply, ChatTurn


class ChatOrchestrator:
    def __init__(self, deps: Deps) -> None:
        self._deps = deps
        self._graph = build_chat_graph(deps)

    def handle(self, turn: ChatTurn, ctx: AuthContext) -> ChatReply:
        out = self._graph.invoke({"ctx": ctx, "turn": turn, "started_at": time.perf_counter(), "events": []})
        return out["reply"]
