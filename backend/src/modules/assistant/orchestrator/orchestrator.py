"""A09 — ChatOrchestrator: điểm vào một lượt chat, chạy đồ thị trong graph/builder.py."""
from __future__ import annotations

import time
from collections.abc import Iterator

from src.core.security import AuthContext
from src.modules.assistant.llm.tracer import default_tracer
from src.modules.assistant.orchestrator.builder import build_chat_graph
from src.modules.assistant.orchestrator.state import Deps
from src.modules.assistant.schemas import ChatReply, ChatTurn


class ChatOrchestrator:
    def __init__(self, deps: Deps) -> None:
        self._deps = deps
        self._graph = build_chat_graph(deps)

    def handle(self, turn: ChatTurn, ctx: AuthContext) -> ChatReply:
        reply = None
        for kind, value in self.handle_stream(turn, ctx):
            if kind == "reply":
                reply = value
        return reply

    def handle_stream(self, turn: ChatTurn, ctx: AuthContext) -> Iterator[tuple[str, object]]:
        """Chạy một lượt, phát ("node", tên_node) khi mỗi node xong rồi ("reply", ChatReply) ở cuối.

        Chỉ phát tiến trình, không phát token của LLM: câu trả lời chỉ ra ngoài sau khi qua Output Guard
        (fail-closed), người bệnh không bao giờ thấy nội dung chưa kiểm tra."""
        started = time.perf_counter()
        msg_id = None
        if self._deps.store is not None:
            # Lưu tin nhắn bệnh nhân TRƯỚC để care_cases / observations trỏ được về nó (ma_tin_nhan).
            msg_id = self._deps.store.save_user_message(ctx, turn)
        state = {"ctx": ctx, "turn": turn, "started_at": started, "events": [], "user_message_id": msg_id}
        # Một trace Langfuse cho cả lượt: span gốc + callback ghi từng node; lời gọi LLM bên trong lồng vào span.
        with default_tracer.span("chat.turn") as span:
            callbacks = default_tracer.callbacks()
            config = {"callbacks": callbacks, "run_name": "chat_graph"} if callbacks else None
            reply: ChatReply | None = None
            for chunk in self._graph.stream(state, config=config, stream_mode="updates"):
                for node, update in chunk.items():
                    if isinstance(update, dict) and "reply" in update:
                        reply = update["reply"]
                    yield "node", node
            if reply is None:
                raise RuntimeError("Đồ thị chat kết thúc mà không có câu trả lời.")
            span.update(metadata={"risk_level": str(getattr(reply, "risk_level", "")),
                                  "fallback_reason": getattr(reply, "fallback_reason", None)})
        yield "reply", reply
