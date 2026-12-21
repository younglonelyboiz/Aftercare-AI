"""Tool: lịch sử check-in theo ngày → `observation.service.list_observations` (kiểm quyền trong service).

Code tự tính ngày nào đã check-in / chưa check-in trong khoảng và viết thành câu nguồn tiếng Việt; agent chỉ chép
lại (output_guard đối chiếu với câu nguồn), không tự đếm. Chỉ tính các ngày thuộc đợt theo dõi và không quá hôm nay.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel, model_validator

from src.core.security import AuthContext
from src.modules.assistant.schemas import Evidence, ToolResult

MAX_RANGE_DAYS = 31


class GetCheckinHistoryArgs(BaseModel):
    ma_dot: UUID
    from_date: date
    to_date: date

    @model_validator(mode="after")
    def _check_range(self):
        if self.from_date > self.to_date:
            raise ValueError("from_date phải trước hoặc bằng to_date")
        if (self.to_date - self.from_date).days >= MAX_RANGE_DAYS:
            raise ValueError(f"khoảng ngày tối đa {MAX_RANGE_DAYS} ngày")
        return self


def _dm(d: date) -> str:
    return d.strftime("%d/%m")


def _dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _num(v) -> str | None:
    """Giá trị số đo từ du_lieu (dạng {"gia_tri": ...} hoặc số)."""
    if isinstance(v, dict):
        v = v.get("gia_tri")
    return None if v is None else str(v)


def summarize(days: list[date], checkins: dict[date, dict], start_note: date | None, today: date) -> str:
    """Câu nguồn: mỗi ý một dòng hoàn chỉnh để agent chép nguyên văn."""
    if not days:
        return "Không có ngày nào trong khoảng này thuộc đợt theo dõi."
    done = [d for d in days if d in checkins]
    missed = [d for d in days if d not in checkins]
    lines = [f"Từ ngày {_dmy(days[0])} đến ngày {_dmy(days[-1])} ({len(days)} ngày): "
             f"đã check-in {len(done)} ngày, chưa có check-in {len(missed)} ngày."]
    if start_note:
        lines.append(f"Đợt theo dõi bắt đầu ngày {_dmy(start_note)} nên chỉ tính từ ngày này.")
    if missed:
        lines.append("Các ngày chưa có check-in: " + ", ".join(_dm(d) for d in missed) + ".")
    if today in missed:
        lines.append("Hôm nay vẫn có thể check-in trong mục Check-in.")
    if done:
        parts = []
        for d in done:
            du = checkins[d]
            pef, spo2 = _num(du.get("pef")), _num(du.get("spo2"))
            extra = ", ".join(x for x in (pef and f"PEF {pef} L/phút", spo2 and f"SpO₂ {spo2}%") if x)
            parts.append(f"{_dm(d)} ({extra})" if extra else _dm(d))
        lines.append("Các ngày đã check-in: " + "; ".join(parts) + ".")
    return "\n".join(lines)


class GetCheckinHistoryTool:
    name = "get_checkin_history"
    description = ("Đọc lịch sử check-in (đo PEF/SpO2, phiếu triệu chứng) theo ngày: ngày nào đã check-in, "
                   "ngày nào chưa. Tham số from_date và to_date (YYYY-MM-DD, tối đa 31 ngày).")
    args_schema = GetCheckinHistoryArgs

    def run(self, args: GetCheckinHistoryArgs, ctx: AuthContext, now: datetime | None = None) -> ToolResult:
        from src.modules.assistant.executors.medication import local_now
        from src.modules.care import service as care_service
        from src.modules.observation import service as obs_service
        from src.workers import demo_clock

        ep = care_service.get_episode(ctx, args.ma_dot)  # kiểm quyền đọc đợt
        today = local_now(now or demo_clock.now()).date()
        start = args.from_date
        started = ep.get("bat_dau_luc")
        start_day = local_now(started).date() if isinstance(started, datetime) and started.tzinfo else None
        start_note = None
        if start_day and start_day > start:
            start, start_note = start_day, start_day
        end = min(args.to_date, today)
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)] if start <= end else []

        checkins: dict[date, dict] = {}
        for o in obs_service.list_observations(ctx, args.ma_dot, limit=400):
            d = o.get("ngay_lich")
            if o.get("loai") == "checkin" and isinstance(d, date) and start <= d <= end and d not in checkins:
                checkins[d] = o.get("du_lieu") or {}  # danh sách mới nhất trước: giữ lần mới nhất trong ngày

        text = summarize(days, checkins, start_note, today)
        data = [{"ngay": d.isoformat(), "da_checkin": d in checkins} for d in days]
        ev = Evidence(kind="ke_hoach", ref_id=self.name, text=text, hash="")
        return ToolResult(self.name, ok=True, data=data, evidence=(ev,))
