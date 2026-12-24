"""Trace gửi Langfuse phải được che định danh (INV-6). Dùng exporter trong bộ nhớ, không gọi mạng."""
import importlib
from dataclasses import dataclass
from typing import Any, TypedDict
from uuid import uuid4

import pytest

from src.modules.assistant.llm import tracer as tracer_mod

PHONE, NAME, EMAIL = "0912345678", "Nguyễn Văn An", "an@example.com"
TEXT = f"Tôi là\n{NAME}, sđt {PHONE}, {EMAIL}. PEF 320, SpO2 95%"


@dataclass
class Turn:
    text: str


class State(TypedDict, total=False):
    turn: Any
    out: Any


@pytest.fixture
def traced(monkeypatch):
    pytest.importorskip("langfuse")
    import langfuse
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter, real = InMemorySpanExporter(), langfuse.Langfuse
    monkeypatch.setattr(tracer_mod, "_load_keys", lambda: True)
    key = f"pk-lf-{uuid4()}"  # khoá riêng từng test: SDK giữ client theo public key
    monkeypatch.setattr(langfuse, "Langfuse", lambda **kw: real(
        public_key=key, secret_key="sk-lf-test", base_url="http://127.0.0.1:9",
        span_exporter=exporter, tracer_provider=TracerProvider(), **kw))
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", key)
    handler_mod = importlib.import_module("langfuse.langchain.CallbackHandler")
    monkeypatch.setattr(handler_mod, "get_client", lambda **_: t._get_client())
    t = tracer_mod.Tracer()

    def dump() -> str:
        t.flush()
        return "\n".join(f"{s.name} {dict(s.attributes)} {s.status.description} "
                         f"{[dict(e.attributes) for e in s.events]}" for s in exporter.get_finished_spans())
    return t, dump


def _run(t, node):
    from langgraph.graph import END, START, StateGraph

    g = StateGraph(State)
    g.add_node("n", node)
    g.add_edge(START, "n")
    g.add_edge("n", END)
    with t.span("chat.turn", input=TEXT) as span:
        span.update(output={"reply": TEXT}, metadata={"note": TEXT})
        g.compile().invoke({"turn": Turn(TEXT)},
                           config={"callbacks": t.callbacks(), "run_name": "chat_graph"})


def test_trace_che_dinh_danh_giu_chi_so_lam_sang(traced):
    t, dump = traced
    _run(t, lambda s: {"out": Turn(s["turn"].text)})
    out = dump()
    assert "chat.turn" in out and "chat_graph" in out
    for pii in (PHONE, NAME, EMAIL):
        assert pii not in out
    assert "PEF 320" in out and "SpO2 95%" in out


def test_loi_trong_node_khong_lo_dinh_danh(traced):
    t, dump = traced

    def boom(s):
        raise RuntimeError(f"[parameters: {s['turn'].text}]")
    with pytest.raises(RuntimeError):
        _run(t, boom)
    out = dump()
    assert "chat_graph" in out
    for pii in (PHONE, NAME, EMAIL):
        assert pii not in out
