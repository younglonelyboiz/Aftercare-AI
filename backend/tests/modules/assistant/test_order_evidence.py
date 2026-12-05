"""Thứ tự bằng chứng trong prompt A14: kế hoạch ở đầu, đoạn tài liệu sắp kiểu kẹp bánh mì."""
from src.modules.assistant.orchestrator.nodes import _default_prompt, order_evidence, sandwich
from src.modules.assistant.schemas import Evidence, ExecutionTrace, ToolResult


def _doc(i):
    return Evidence(kind="tai_lieu", ref_id=f"CHK-T-P00{i}-001", text=f"đoạn {i}", hash=str(i))


def test_sandwich_puts_best_at_both_ends():
    assert sandwich([1, 2, 3, 4, 5]) == [1, 3, 5, 4, 2]
    assert sandwich([1, 2]) == [1, 2] and sandwich([]) == []


def test_plan_first_then_documents_sandwiched():
    plan = Evidence(kind="ke_hoach", ref_id="plan", text="kế hoạch", hash="p")
    docs = [_doc(i) for i in range(1, 6)]
    out = order_evidence([docs[0], plan, *docs[1:]])
    assert out[0] is plan
    assert [e.ref_id[-6:-4] for e in out[1:]] == ["01", "03", "05", "04", "02"]


def test_prompt_uses_sandwich_order():
    docs = [_doc(i) for i in range(1, 6)]
    p = _default_prompt("hỏi", ExecutionTrace(plan=None, results=(ToolResult("search_knowledge", ok=True,
                                                                             evidence=tuple(docs)),)))
    pos = [p.index(f"đoạn {i}") for i in (1, 3, 5, 4, 2)]
    assert pos == sorted(pos)
