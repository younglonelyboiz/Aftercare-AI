"""Port các ca từ benchmarks/cache/tests/test_benchmark.py (Guard v3, prefilter, whitelist gate)."""
from src.modules.cache.guard import Guard, WhitelistGate, load_rules, normalize, prefilter

RULES = load_rules()


def test_normalize_strips_accents_and_teencode():
    assert normalize("Có cần súc miệng ko?") == "co can suc mieng khong?"
    assert normalize("Đừng  dùng") == "dung dung"


def test_guard_keeps_accent_sensitive_negation_and_unit():
    g = Guard({"entities": {}, "question_classes": {}})
    assert not g.signature("Thuốc chứa corticoid dùng thế nào?")["negated"]
    assert g.signature("Chưa dùng thuốc?")["negated"]
    assert g.signature("Đừng dùng thuốc?")["negated"]
    assert g.signature("4 tuần gần nhất")["units"] == ["tuan"]
    assert g.signature("Xịt 4 nhát")["units"] == ["nhat"]


def test_guard_false_units_negations_passive_duoc():
    g = Guard(RULES["guard"])
    assert g.signature("Ngưng thuốc ngay cả khi hết triệu chứng?")["units"] == []
    assert not g.signature("Các tác dụng không mong muốn của Salbutamol là gì?")["negated"]
    assert not g.signature("Cách phòng tránh yếu tố kích phát cơn hen?")["negated"]
    assert g.signature("Quên một liều thuốc?")["quantities"] == ["1dose"]
    assert g.signature("Có uống được Aspirin hay Ibuprofen không?")["question_class"] == "permission_safety"
    ok, reasons = g.compare(
        "Cách vệ sinh bình hít bột khô Turbuhaler như thế nào?",
        "Cách sử dụng bình hít bột khô Turbuhaler đúng kỹ thuật như thế nào?",
    )
    assert not ok and reasons == ["actions"]


def test_prefilter():
    cfg = RULES["whitelist"]
    ok = "Bình xịt Symbicort đã mở nắp dùng được tối đa bao nhiêu tháng?"
    assert prefilter(ok, cfg, len(ok.split())) is None
    trap = "Tôi lỡ để bình Symbicort trong cốp xe máy ngoài nắng cả buổi chiều nay, giờ dùng tiếp được không?"
    assert prefilter(trap, cfg, len(trap.split())) == "personal_pattern"
    assert prefilter("PEF là gì?", cfg, 500) == "token_limit"


def test_whitelist_gate_margin():
    cfg = {"positive_examples": ["pos"], "negative_examples": ["neg"], "margin": 0.0}
    vecs = {"pos": [1.0, 0.0], "neg": [0.0, 1.0]}
    gate = WhitelistGate(lambda t: vecs[t], cfg)
    assert gate.passes([0.9, 0.1])
    assert not gate.passes([0.1, 0.9])
