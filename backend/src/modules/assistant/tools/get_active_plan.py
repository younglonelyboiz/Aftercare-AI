"""Tool: đọc kế hoạch chăm sóc đang hiệu lực của đợt → `care.service.get_active_plan`."""
from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel

from src.core.security import AuthContext
from src.modules.assistant.schemas import Evidence, ToolResult


class GetActivePlanArgs(BaseModel):
    ma_dot: UUID


class GetActivePlanTool:
    name = "get_active_plan"
    description = "Đọc kế hoạch chăm sóc đã duyệt của đợt đang theo dõi (thuốc, giờ, ngưỡng, hướng dẫn)."
    args_schema = GetActivePlanArgs

    def run(self, args: GetActivePlanArgs, ctx: AuthContext) -> ToolResult:
        from src.modules.care import service as care_service  # chỉ import service (04 mục 5)

        plan = care_service.get_active_plan(ctx, args.ma_dot)  # service kiểm tra quyền, raise ToolPermissionError
        if plan is None:
            return ToolResult(self.name, ok=True, data=None)
        ev = Evidence(kind="ke_hoach", ref_id=str(plan["id"]), text=render_plan(plan["noi_dung"]),
                      hash=str(plan.get("phien_ban", "")))
        return ToolResult(self.name, ok=True, data=plan, evidence=(ev,))


def _vn_date(v) -> str:
    y, m, d = str(v)[:10].split("-")
    return f"{d}/{m}/{y}"


def _date_range(tu, den) -> str:
    if tu and den:
        return f"từ ngày {_vn_date(tu)} đến hết ngày {_vn_date(den)}"
    if den:
        return f"đến hết ngày {_vn_date(den)}"
    if tu:
        return f"bắt đầu từ ngày {_vn_date(tu)}"
    return ""


def render_plan(nd: dict) -> str:
    """Kế hoạch -> các câu tiếng Việt hoàn chỉnh, mỗi câu một dòng.

    Output Guard (OUT-GROUNDING) chỉ cho qua câu trả lời trùng NGUYÊN VĂN câu nguồn, nên nguồn kế hoạch
    phải là câu chép lại được (không phải dict/JSON). Không đưa mã định danh vào văn bản.
    """
    lines: list[str] = []
    for m in nd.get("thuoc") or []:
        ten, lieu = m.get("ten", ""), (m.get("lieu") or "").strip()
        lieu_txt = f" {lieu} mỗi lần" if lieu and "TODO" not in lieu else ""
        if m.get("cach_dung") == "theo_lich":
            gio = " và ".join(m.get("gio") or [])
            lines.append(f"Thuốc {ten} được dùng{lieu_txt} theo lịch lúc {gio}.")
        else:
            dk = (m.get("dieu_kien") or "khi cần").rstrip(". ")
            lines.append(f"Thuốc cắt cơn {ten} được dùng{lieu_txt} {dk[0].lower() + dk[1:] if dk else 'khi cần'}.")
        han = _date_range(m.get("tu_ngay"), m.get("den_ngay"))
        if han:  # câu riêng, để câu liều/giờ ở trên giữ nguyên văn
            lines.append(f"Thuốc {ten} dùng {han}.")
    nen = nd.get("chi_so_nen") or {}
    if nen.get("pef"):
        lines.append(f"Lưu lượng đỉnh (PEF) tốt nhất của bạn là {nen['pef']} L/phút.")
    if nen.get("spo2"):
        lines.append(f"SpO2 nền của bạn là {nen['spo2']}%.")
    td = nd.get("theo_doi") or {}
    if td.get("gio"):
        n = td.get("moi_n_ngay", 1)
        lines.append(f"Bạn check-in đo PEF và trả lời phiếu triệu chứng lúc {td['gio']} {'hằng ngày' if n == 1 else f'mỗi {n} ngày'}.")
    hd = nd.get("huong_dan_hanh_dong") or {}
    for key, label in (("xanh", "xanh"), ("vang", "vàng"), ("do", "đỏ")):
        if hd.get(key):
            lines.append(f"Vùng {label}: {hd[key].rstrip('. ')}.")
    for x in nd.get("huong_dan_khac") or []:
        lines.append(x.rstrip(". ") + ".")
    return "\n".join(lines)
