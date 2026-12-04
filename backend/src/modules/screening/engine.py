"""A06 Screening engine: tất định, KHÔNG dùng LLM.

Đọc `rules/asthma_v1.yaml`, đánh giá `observations.du_lieu` (+ ngưỡng ghi đè của kế hoạch
`care_plans.noi_dung.nguong`) và trả vùng XANH/VANG/DO/CHUA_DU_DU_LIEU cùng các quy tắc khớp.
Không truy cập DB: lịch sử sàng lọc của đợt do service truyền vào.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

RULES_PATH = Path(__file__).parent / "rules" / "asthma_v1.yaml"
OPS = {"lt", "lte", "gt", "gte", "eq", "in", "is_true"}


@dataclass(frozen=True)
class ScreeningOutcome:
    ket_qua: str                      # XANH | VANG | DO | CHUA_DU_DU_LIEU
    rule_version: str
    matched: tuple[dict, ...] = ()    # {"id","muc","ly_do","nguon"}
    inputs: dict[str, Any] = field(default_factory=dict)  # giá trị đầu vào đã dùng
    params: dict[str, float] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()

    @property
    def rule_ids(self) -> list[str]:
        return [m["id"] for m in self.matched]

    def to_ly_do(self) -> dict:
        """Dạng lưu vào screening_results.ly_do (đủ để giải thích)."""
        return {"quy_tac": list(self.matched), "dau_vao": self.inputs,
                "tham_so": self.params, "canh_bao": list(self.warnings)}


@lru_cache
def load_rules(path: str | None = None) -> dict:
    with open(path or RULES_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _value(du_lieu: Mapping[str, Any], name: str) -> Any:
    """Giá trị của trường nếu trang_thai = co_du_lieu; ngược lại None (thiếu, KHÔNG phải 0/false)."""
    item = du_lieu.get(name)
    if not isinstance(item, Mapping) or item.get("trang_thai") != "co_du_lieu":
        return None
    return item.get("gia_tri")


def resolve_params(rules: dict, plan: Mapping[str, Any] | None) -> tuple[dict, list[str]]:
    """Ngưỡng mặc định, ghi đè bằng plan.nguong nếu nằm trong `cho_phep`; ngoài khoảng thì bỏ qua + cảnh báo."""
    params, warnings = {}, []
    override = (plan or {}).get("nguong") or {}
    for name, spec in rules["params"].items():
        value = spec["mac_dinh"]
        if name in override and override[name] is not None:
            lo, hi = spec["cho_phep"]
            cand = override[name]
            if isinstance(cand, (int, float)) and not isinstance(cand, bool) and lo <= cand <= hi:
                value = cand
            else:
                warnings.append(f"Bo qua nguong ghi de {name}={cand!r}: ngoai khoang cho phep [{lo}, {hi}]")
        params[name] = value
    if params["pef_do_pct"] >= params["pef_vang_pct"]:
        warnings.append("Bo qua nguong PEF ghi de: pef_do_pct >= pef_vang_pct")
        params["pef_do_pct"] = rules["params"]["pef_do_pct"]["mac_dinh"]
        params["pef_vang_pct"] = rules["params"]["pef_vang_pct"]["mac_dinh"]
    if params["spo2_do"] >= params["spo2_vang"]:
        warnings.append("Bo qua nguong SpO2 ghi de: spo2_do >= spo2_vang")
        params["spo2_do"] = rules["params"]["spo2_do"]["mac_dinh"]
        params["spo2_vang"] = rules["params"]["spo2_vang"]["mac_dinh"]
    return params, warnings


def _vang_keo_dai_24h(history: Iterable[tuple[str, datetime]], now: datetime) -> bool:
    """Có VANG >= 24 giờ trước và từ đó tới nay không có XANH (history: (ket_qua, thời điểm))."""
    items = sorted(history, key=lambda h: h[1])
    last_green = max((t for k, t in items if k == "XANH"), default=None)
    streak = [t for k, t in items if k == "VANG" and (last_green is None or t > last_green)]
    return bool(streak) and now - min(streak) >= timedelta(hours=24)


def _leaf(cond: dict, ctx: dict, params: dict, matched_levels: set[str]) -> bool:
    if "rule_matched_any_of_level" in cond:
        return cond["rule_matched_any_of_level"] in matched_levels
    val = ctx.get(cond["field"])
    if val is None:                       # thiếu dữ liệu -> quy tắc không khớp
        return False
    op, want = cond["op"], cond.get("value")
    if isinstance(want, str) and want.startswith("$"):
        want = params[want[1:]]
    if op == "is_true":
        return val is True
    if op == "eq":
        return val == want
    if op == "in":
        return val in want
    if op == "lt":
        return val < want
    if op == "lte":
        return val <= want
    if op == "gt":
        return val > want
    if op == "gte":
        return val >= want
    raise ValueError(f"op khong ho tro: {op}")


def _eval(cond: dict, ctx: dict, params: dict, levels: set[str]) -> bool:
    if "any" in cond:
        return any(_eval(c, ctx, params, levels) for c in cond["any"])
    if "all" in cond:
        return all(_eval(c, ctx, params, levels) for c in cond["all"])
    return _leaf(cond, ctx, params, levels)


def _render(text: str, params: dict) -> str:
    out = text
    for k, v in params.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def evaluate(
    du_lieu: Mapping[str, Any],
    plan: Mapping[str, Any] | None = None,
    history: Iterable[tuple[str, datetime]] = (),
    now: datetime | None = None,
) -> ScreeningOutcome:
    """`plan` = care_plans.noi_dung (chi_so_nen, nguong); `history` = kết quả sàng lọc trước đó của đợt."""
    rules = load_rules()
    now = now or datetime.now(timezone.utc)
    params, warnings = resolve_params(rules, plan)

    ctx: dict[str, Any] = {name: _value(du_lieu, name) for name in rules["fields"]}
    baseline = ((plan or {}).get("chi_so_nen") or {}).get("pef")
    pef = ctx.get("pef")
    ctx["pef_pct"] = pef * 100 / baseline if pef is not None and baseline else None
    ctx["vang_keo_dai_24h"] = True if _vang_keo_dai_24h(history, now) else None

    matched: list[dict] = []
    levels: set[str] = set()

    def run(rule: dict) -> None:
        if _eval(rule["dieu_kien"], ctx, params, levels):
            matched.append({"id": rule["id"], "muc": rule["muc"],
                            "ly_do": _render(rule["ly_do"], params), "nguon": rule["nguon"]})

    deferred = []
    # R09 phụ thuộc "đã có VANG"; xét sau các quy tắc khác (arbiter.thu_tu ghi chú).
    for rule in rules["rules"]:
        if "rule_matched_any_of_level" in str(rule["dieu_kien"]):
            deferred.append(rule)
        else:
            run(rule)
    levels.update(m["muc"] for m in matched)
    for rule in deferred:
        run(rule)

    used = {k: v for k, v in ctx.items() if v is not None and k != "vang_keo_dai_24h"}
    if ctx["vang_keo_dai_24h"]:
        used["vang_keo_dai_24h"] = True

    kinds = {m["muc"] for m in matched}
    if "DO" in kinds:
        zone = "DO"
    elif "VANG" in kinds:
        zone = "VANG"
    else:
        groups = rules["arbiter"]["chua_du_du_lieu_khi"]["can_it_nhat_mot_nhom_day_du"]
        full = any(all(ctx.get(f) is not None for f in g) for g in groups)
        zone = rules["arbiter"]["mac_dinh"] if full else "CHUA_DU_DU_LIEU"
    return ScreeningOutcome(zone, rules["version"], tuple(matched), used, params, tuple(warnings))


def _zone_text(plan: Mapping[str, Any] | None, zone: str) -> str:
    return ((plan or {}).get("huong_dan_hanh_dong") or {}).get(zone.lower()) or "theo kế hoạch hành động của bác sĩ"


def _reliever(plan: Mapping[str, Any] | None) -> str:
    for med in (plan or {}).get("thuoc") or []:
        if med.get("cach_dung") == "khi_can" and med.get("ten"):
            return med["ten"]
    return "thuốc cắt cơn"


def guidance(ket_qua: str, plan: Mapping[str, Any] | None = None) -> dict:
    """{"tieu_de","cac_buoc":[...],"mo_ho_so":{loai_viec,uu_tien}|None} từ yaml, điền {thuoc_cat_con}/{huong_dan_vung}."""
    g = load_rules()["huong_dan"][ket_qua]
    steps = [s.replace("{thuoc_cat_con}", _reliever(plan)).replace("{huong_dan_vung}", _zone_text(plan, ket_qua))
             for s in g["cac_buoc"]]
    return {"tieu_de": g["tieu_de"], "cac_buoc": steps, "mo_ho_so": g.get("mo_ho_so")}
