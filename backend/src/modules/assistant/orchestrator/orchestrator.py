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
        started = time.perf_counter()
        msg_id = None
        if self._deps.store is not None:
            # Lưu tin nhắn bệnh nhân TRƯỚC để care_cases / observations trỏ được về nó (ma_tin_nhan).
            msg_id = self._deps.store.save_user_message(ctx, turn)
        out = self._graph.invoke({"ctx": ctx, "turn": turn, "started_at": started, "events": [],
                                  "user_message_id": msg_id})
        return out["reply"]
