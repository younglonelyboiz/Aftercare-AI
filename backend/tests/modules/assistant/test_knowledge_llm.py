import sys
from uuid import uuid4

import pytest

from src.core.security import AuthContext
from src.modules.assistant.llm.gateway import EchoGateway, GatewayTimeout, LLMGateway
from src.modules.assistant.llm.pii_redactor import default_pii_redactor
from src.modules.assistant.llm.tracer import Tracer
from src.modules.assistant.prompts import build_grounded_prompt, load
import src.modules.knowledge.service as ks


def test_snapshot_rong_hoac_sai_dang_la_khong_hop_le():
    assert ks.is_snapshot_valid({}) is False
    assert ks.is_snapshot_valid({"chunks": []}) is False


def test_search_chi_tra_chunk_da_duyet(monkeypatch):
    class R:
        def retrieve(self, q, top_k=3, allowed_ids=None):
            return [{"chunk_id": "c1", "content": "Nội dung"}, {"chunk_id": "c2", "content": "Chưa duyệt"}]
    monkeypatch.setattr(ks, "approved_chunk_ids", lambda session=None: {"c1"})
    ks.set_retriever(R())
    try:
        ev = ks.search("q", AuthContext(uuid4(), "benh_nhan"))
    finally:
        ks.set_retriever(None)
    assert [e.ref_id for e in ev] == ["c1"]
    assert ev[0].kind == "tai_lieu" and len(ev[0].hash) == 64


def test_pii_redacted_before_provider_call():
    seen = {}

    class FakeChat:  # giống chat model LangChain: invoke(messages) -> AIMessage
        def invoke(self, messages):
            seen["messages"] = messages
            from langchain_core.messages import AIMessage
            return AIMessage(content="ok")

    g = LLMGateway(openrouter_client=FakeChat())
    out = g.generate("Liên hệ 0912345678 hoặc a@b.com, BN-TEST-01", system="sys")
    assert out.text == "ok"
    assert [m.type for m in seen["messages"]] == ["system", "human"]
    body = seen["messages"][1].content
    assert "0912345678" not in body and "a@b.com" not in body and "BN-TEST-01" not in body


def test_timeout_raises():
    class FakeChat:
        def invoke(self, messages):
            raise TimeoutError("t")

    with pytest.raises(GatewayTimeout):
        LLMGateway(openrouter_client=FakeChat()).generate("x")


def test_tracer_noop():
    with Tracer().span("x") as s:
        s.update(a=1)


def test_echo_and_prompts():
    assert EchoGateway().generate("hi").model == "echo"
    assert "Aftercare-AI" in load("answer")
    p, mod = build_grounded_prompt("ctx", "câu hỏi")
    assert "<patient_message>" in p and mod is False
