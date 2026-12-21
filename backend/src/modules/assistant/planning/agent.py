"""Agent loop chỉ-đọc cho câu cá nhân L2 MISS: LLM quyết định -> code kiểm tra -> tool -> quan sát -> LLM quyết định tiếp.

Khác Planner (chọn tool một lần): LLM thấy kết quả tool (status ok / no_data / invalid_args) rồi mới quyết định
gọi thêm hay trả lời. Code giữ quyền:
- chỉ tool trong allowlist chỉ-đọc; ma_dot luôn lấy từ phiên;
- chặn gọi trùng (cùng tool, cùng tham số); tối đa MAX_TOOL_CALLS lần gọi tool, MAX_ROUNDS lượt LLM;
- số liệu tuân thủ dùng thuốc do code tính (executors.medication.compute_adherence_range), LLM chỉ chép câu nguồn;
- LLM lỗi / JSON hỏng / tool từ chối quyền / tool lỗi kỹ thuật / hết ngân sách -> dừng, node trả canned_reply + menu.
Câu trả lời cuối vẫn qua output_guard đầy đủ (giữ OUT-GROUNDING) với evidence là các câu quan sát.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from src.core.security import AuthContext
from src.modules.assistant import prompts
from src.modules.assistant.schemas import Evidence, ToolResult
from src.modules.assistant.tools.base import ToolPermissionError
from src.modules.assistant.tools.get_medication_logs import MAX_RANGE_DAYS

PROMPT_VERSION = "agent-v4"  # v4: thêm get_checkin_history
MAX_ROUNDS = 4  # lượt LLM tối đa (gồm lượt trả lời)
MAX_TOOL_CALLS = 3
WEB_ACTION = "thao_tac_web"  # công cụ ảo: đề xuất thao tác web (planning/web_actions.py), không chạy API


@dataclass
class Observation:
    tool: str
    args: dict
    status: str  # ok | no_data | invalid_args | duplicate | not_allowed
    text: str


@dataclass
class AgentResult:
    answer: str | None = None
    stop_reason: str = ""  # answer | action | no_tool | llm_error | forbidden | tool_error | budget | timeout
    observations: list[Observation] = field(default_factory=list)
    results: list[ToolResult] = field(default_factory=list)  # kết quả ok / no_data, kèm evidence cho output_guard
    llm_calls: int = 0
    tool_calls: int = 0
    rounds: list[dict] = field(default_factory=list)  # trace từng lượt (để đo)
    action: Any = None  # thao tác web đã kiểm tra (web_actions), khi stop_reason == "action"

    @property
    def tools_used(self) -> list[str]:
        return [o.tool for o in self.observations if o.status in ("ok", "no_data")]


def _day(v) -> date | None:
    if v is None or isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


class AgentLoop:
    def __init__(self, gateway, *, timeout_s: float = 15.0, deadline_s: float = 45.0,
                 max_rounds: int = MAX_ROUNDS, max_tool_calls: int = MAX_TOOL_CALLS,
                 web_actions: bool = True) -> None:
        self._gateway = gateway
        self._web_actions = web_actions
        self._timeout = timeout_s
        self._deadline = deadline_s
        self._max_rounds = max_rounds
        self._max_calls = max_tool_calls

    # ---------- vòng lặp ----------
    def run(self, text: str, ctx: AuthContext, registry, now: datetime) -> AgentResult:
        from src.modules.assistant.executors.medication import local_now
        from src.modules.assistant.guards.input_guard import _wrap, parse_json_object

        res = AgentResult()
        today = local_now(now).date()
        system = self._system(registry, today)
        history: list[str] = [_wrap(text)]
        seen: set[str] = set()
        plan_cache: dict[str, Any] = {}
        t0 = time.monotonic()

        for _ in range(self._max_rounds):
            if time.monotonic() - t0 > self._deadline:
                res.stop_reason = "timeout"
                return res
            budget_left = self._max_calls - res.tool_calls
            prompt = "\n\n".join(history) + (
                "\n\nĐã hết lượt gọi công cụ: chỉ được trả {\"answer\": ...}." if budget_left <= 0 else "")
            try:
                res.llm_calls += 1
                obj = parse_json_object(self._gateway.generate(prompt, system=system, max_tokens=800,
                                                               timeout_s=self._timeout).text)
            except Exception as e:  # timeout / provider lỗi / JSON hỏng
                res.stop_reason = "llm_error"
                res.rounds.append({"loi": f"{type(e).__name__}"})
                return res

            if isinstance(obj.get("answer"), str) and obj["answer"].strip():
                res.rounds.append({"answer": True})
                if not res.results:  # trả lời khi chưa đọc được dữ liệu: không có nguồn để guard đối chiếu
                    res.stop_reason = "no_tool"
                    return res
                res.answer = obj["answer"].strip()
                res.stop_reason = "answer"
                return res

            calls = obj.get("calls")
            if not isinstance(calls, list):
                res.stop_reason = "llm_error"
                res.rounds.append({"loi": "sai_dinh_dang"})
                return res
            if not calls:
                res.rounds.append({"calls": []})
                res.stop_reason = "no_tool"
                return res
            if budget_left <= 0:
                res.stop_reason = "budget"
                return res

            action, round_obs = self._web_action(calls, res)
            if action is not None:
                res.action = action
                res.stop_reason = "action"
                return res
            calls = [c for c in calls if not (isinstance(c, dict) and c.get("tool") == WEB_ACTION)]

            for raw in calls:
                if res.tool_calls >= self._max_calls:
                    break
                obs = self._call(raw, ctx, registry, now, seen, plan_cache, res)
                if obs is not None and obs.status not in ("ok", "no_data"):
                    res.observations.append(obs)
                if obs is None:  # forbidden / tool_error: đã ghi stop_reason
                    res.rounds.append({"calls": [o.__dict__ for o in round_obs]})
                    return res
                round_obs.append(obs)
            res.rounds.append({"calls": [{"tool": o.tool, "args": o.args, "status": o.status} for o in round_obs]})
            history.append("\n".join(
                f"<observation tool=\"{o.tool}\" args='{json.dumps(o.args, ensure_ascii=False)}' "
                f"status=\"{o.status}\">\n{o.text}\n</observation>" for o in round_obs))

        res.stop_reason = "budget"
        return res

    # ---------- thao tác web ----------
    def _web_action(self, calls: list, res: AgentResult):
        """Lời gọi thao_tac_web hợp lệ đầu tiên -> (model thao tác, []): vòng lặp dừng, code dựng thẻ.
        Sai tham số -> (None, [quan sát invalid_args]) để lượt sau agent sửa. Không tính vào ngân sách công cụ."""
        from src.modules.assistant.planning import web_actions

        bad: list[Observation] = []
        for raw in calls:
            if not (isinstance(raw, dict) and raw.get("tool") == WEB_ACTION):
                continue
            args = dict(raw.get("args") or {})
            if not self._web_actions:
                bad.append(Observation(WEB_ACTION, args, "not_allowed", "Công cụ không nằm trong danh sách được phép."))
                continue
            action, why = web_actions.validate(args)
            if action is not None:
                res.rounds.append({"action": action.model_dump()})
                return action, []
            bad.append(Observation(WEB_ACTION, args, "invalid_args", f"Tham số không hợp lệ: {why}"))
        res.observations.extend(bad)
        return None, bad

    # ---------- một lần gọi tool ----------
    def _call(self, raw: Any, ctx, registry, now, seen, plan_cache, res: AgentResult) -> Observation | None:
        if not isinstance(raw, dict) or not registry.has(str(raw.get("tool"))):
            return Observation(str(raw.get("tool") if isinstance(raw, dict) else raw), {}, "not_allowed",
                               "Công cụ không nằm trong danh sách được phép.")
        name = raw["tool"]
        args = {k: v for k, v in (raw.get("args") or {}).items() if k != "ma_dot" and v not in (None, "")}
        if name == "get_medication_logs" and not ({"ngay", "from_date", "to_date"} & set(args)):
            from src.modules.assistant.executors.medication import local_now
            args["ngay"] = local_now(now).date().isoformat()  # không nêu ngày -> hôm nay, không lấy cả đợt
        if name == "get_checkin_history" and not ({"from_date", "to_date"} & set(args)):
            from src.modules.assistant.executors.medication import local_now
            today = local_now(now).date()  # không nêu ngày -> 7 ngày gần nhất
            args["from_date"], args["to_date"] = (today - timedelta(days=6)).isoformat(), today.isoformat()
        clamped = name in ("get_medication_logs", "get_checkin_history") and _clamp_range(args)
        key =name + json.dumps(args, sort_keys=True, ensure_ascii=False)
        if key in seen:
            return Observation(name, args, "duplicate", "Đã gọi công cụ này với đúng tham số này.")
        seen.add(key)
        tool = registry.get(name)
        try:
            parsed = tool.args_schema.model_validate({**args, "ma_dot": str(ctx.ma_dot)})
        except ValidationError as e:
            return Observation(name, args, "invalid_args", f"Tham số không hợp lệ: {e.errors()[0].get('msg', '')}")
        res.tool_calls += 1
        try:
            r = tool.run(parsed, ctx)
        except ToolPermissionError:
            res.stop_reason = "forbidden"
            return None
        except Exception:
            res.stop_reason = "tool_error"
            return None
        if not r.ok:
            res.stop_reason = "tool_error"
            return None
        if name == "get_active_plan" and r.data is not None:
            plan_cache["plan"] = r.data
        text, evidence = self._observe(r, parsed, ctx, registry, now, plan_cache)
        if clamped:  # khoảng quá dài: chỉ tra MAX_RANGE_DAYS ngày gần nhất và nói rõ trong câu nguồn
            text = f"Hệ thống chỉ tra tối đa {MAX_RANGE_DAYS} ngày gần nhất.\n{text}"
            evidence = (Evidence("ke_hoach", name, text, ""),)
        status = "ok" if (r.data not in (None, [], {})) else "no_data"
        res.results.append(ToolResult(name, ok=True, data=r.data, evidence=evidence))
        res.observations.append(Observation(name, args, status, text))
        return res.observations[-1]

    def _observe(self, r: ToolResult, args, ctx, registry, now, plan_cache) -> tuple[str, tuple[Evidence, ...]]:
        """Kết quả tool -> câu nguồn tiếng Việt (để LLM chép và Guard đối chiếu)."""
        from src.modules.assistant.orchestrator.nodes import _data_text

        if r.tool == "get_medication_logs":
            text = self._adherence_text(r.data or [], args, ctx, registry, now, plan_cache) or _data_text(r)
        elif r.evidence:
            return "\n".join(e.text for e in r.evidence), tuple(r.evidence)
        elif r.tool == "get_active_plan" and isinstance(r.data, dict):
            from src.modules.assistant.tools.get_active_plan import render_plan
            text = render_plan(r.data.get("noi_dung") or {}) or "Không có dữ liệu."
        else:
            text = _data_text(r) or "Không có dữ liệu."
        return text, (Evidence("ke_hoach", r.tool, text, ""),)

    def _adherence_text(self, logs, args, ctx, registry, now, plan_cache) -> str:
        """Code tính số liều theo lịch / đã ghi nhận / chưa ghi nhận trong khoảng ngày đã tra.
        Cần kế hoạch để biết lịch: dùng kế hoạch agent đã đọc, nếu chưa có thì code tự đọc (không tính vào ngân sách)."""
        from src.modules.assistant.executors.medication import compute_adherence_range, local_now, render_adherence

        start = _day(args.ngay) or _day(args.from_date)
        end = _day(args.ngay) or _day(args.to_date)
        if start is None and end is None:
            start = end = local_now(now).date()
        start = start or end
        end = end or local_now(now).date()
        plan = plan_cache.get("plan")
        if plan is None and registry.has("get_active_plan"):
            try:
                tool = registry.get("get_active_plan")
                plan = tool.run(tool.args_schema.model_validate({"ma_dot": str(ctx.ma_dot)}), ctx).data
            except Exception:
                plan = None
            plan_cache["plan"] = plan
        return adherence_text(plan, logs, start, end, now)

    def _system(self, registry, today: date) -> str:
        spec = "\n".join(
            f"- {t.name}: {t.description} args={json.dumps({k: v for k, v in t.args_schema.get('properties', {}).items() if k != 'ma_dot'}, ensure_ascii=False)}"
            for t in registry.specs())
        if self._web_actions:
            from src.modules.assistant.planning import web_actions
            spec += "\n" + web_actions.SPEC
        return (prompts.load("agent").replace("{tools}", spec).replace("{today}", today.isoformat()))


def adherence_text(plan: dict | None, logs, start: date, end: date, now: datetime) -> str:
    """Câu nguồn tuân thủ dùng thuốc trong [start, end], do code tính (dùng chung cho agent và seed PLAN)."""
    from src.modules.assistant.executors.medication import compute_adherence_range, local_now, render_adherence

    if not plan:
        return ""
    approved = plan.get("duyet_luc")
    plan_start = local_now(approved).date() if isinstance(approved, datetime) and approved.tzinfo else _day(approved)
    return render_adherence(compute_adherence_range(plan.get("noi_dung") or {}, logs, start, end, now, plan_start))


def _clamp_range(args: dict) -> bool:
    """from_date..to_date dài hơn MAX_RANGE_DAYS -> giữ to_date, dời from_date về MAX_RANGE_DAYS ngày gần nhất.
    Câu "từ lúc bắt đầu theo dõi" với đợt dài vẫn trả lời được thay vì invalid_args rồi dừng."""
    try:
        start, end = _day(args.get("from_date")), _day(args.get("to_date"))
    except ValueError:
        return False  # ngày không tồn tại: để schema báo invalid_args
    if start is None or end is None or (end - start).days < MAX_RANGE_DAYS:
        return False
    args["from_date"] = (end - timedelta(days=MAX_RANGE_DAYS - 1)).isoformat()
    return True
