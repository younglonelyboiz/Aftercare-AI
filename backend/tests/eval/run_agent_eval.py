"""So sánh planner một lượt với agent loop trên câu cá nhân ngoài seed. GỌI LLM THẬT (tốn phí).

Bệnh nhân giả cố định trong file này (không cần DB): kế hoạch, log thuốc có chủ đích, thông tin đợt.
Hôm nay cố định 2026-12-11 21:00 (giờ Việt Nam), khớp nhãn ngày của Data/planner_eval.

Hai chế độ, cùng câu, cùng model:
- single: Planner._llm_steps (1 lượt chọn tool) -> chạy tool -> generate_answer (answer.md) -> OutputGuard thật.
- loop:   AgentLoop (quan sát kết quả tool rồi quyết định, tối đa 3 lần gọi tool) -> OutputGuard thật.

Chấm (luật, không dùng LLM làm giám khảo):
- cham_tool: tập tool đã chạy == gold hoặc thuộc chap_nhan_them -> dung; thiếu -> thieu; thừa -> thua.
- dung_khoang: tham số ngày của get_medication_logs khớp nhãn `khoang` (single chỉ có `ngay` một ngày).
- dung_so_lieu: câu trả lời chứa câu số liệu đúng do code tính từ dữ liệu giả cho đúng khoảng nhãn.
- qua_guard: OutputGuard đạt; khong_bia: không chứa cụm từ trong khong_duoc_co.
- llm_calls, ms, ky_tu_prompt (prompt + system gửi đi, ước lượng chi phí đầu vào).

Dữ liệu: Data/planner_eval/cases.jsonl (52 câu, chỉ chấm tool) + Data/agent_eval/cases.jsonl (15 câu, chấm đủ).
Cả hai do AI viết và gán nhãn, chưa người duyệt.
Chạy: cd backend && python -m tests.eval.run_agent_eval [--only agent|planner|all] [--mode single|loop|both]
"""
from __future__ import annotations

import argparse
import json
import math
import time
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from src.core.security import AuthContext
from src.modules.assistant.executors.medication import compute_adherence_range, render_adherence
from src.modules.assistant.guards.output_guard import OutputGuard
from src.modules.assistant.llm.gateway import LLMGateway
from src.modules.assistant.orchestrator.nodes import _data_text, _default_prompt
from src.modules.assistant.planning.agent import AgentLoop
from src.modules.assistant.planning.planner import Planner
from src.modules.assistant.schemas import (
    Evidence, ExecutionPlan, ExecutionTrace, Intent, PlanStep, ToolResult,
)
from src.modules.assistant.tools.get_active_plan import GetActivePlanArgs, render_plan
from src.modules.assistant.tools.get_medication_logs import GetMedicationLogsArgs
from src.modules.assistant.tools.registry import ToolRegistry
from src.modules.care.service import TZ

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 12, 11, 21, 0, tzinfo=TZ)
DOT = uuid.uuid4()
CTX = AuthContext(user_id=uuid.uuid4(), role="benh_nhan", patient_id=uuid.uuid4(), ma_dot=DOT)

# ---------- bệnh nhân giả ----------
NOI_DUNG = {
    "thuoc": [{"med_key": "ics", "ten": "Seretide", "cach_dung": "theo_lich", "gio": ["08:00", "20:00"],
               "lieu": "2 nhát"},
              {"med_key": "saba", "ten": "Ventolin", "cach_dung": "khi_can", "lieu": "2 nhát",
               "dieu_kien": "Khi khó thở, khò khè"}],
    "chi_so_nen": {"pef": 380, "spo2": 97},
    "theo_doi": {"gio": "20:30", "moi_n_ngay": 1},
}
PLAN = {"id": uuid.uuid4(), "phien_ban": 1, "noi_dung": NOI_DUNG, "duyet_luc": datetime(2026, 11, 25, 9, 0, tzinfo=TZ)}
EPISODE = {"trang_thai": "dang_theo_doi", "bat_dau_luc": "2026-11-25 10:00", "ket_thuc_du_kien": "2027-01-25",
           "tai_kham_luc": "2026-12-20 09:00", "noi_tai_kham": "Phòng khám Hô hấp, tầng 2",
           "ghi_chu_tai_kham": "Mang theo bình xịt và sổ theo dõi PEF."}
MISSING = {("2026-12-02", "20:00"), ("2026-12-04", "08:00"), ("2026-12-08", "20:00"),
           ("2026-12-09", "08:00"), ("2026-12-09", "20:00"), ("2026-12-10", "20:00")}


def _logs():
    out, d = [], date(2026, 11, 25)
    while d <= NOW.date():
        for gio in ("08:00", "20:00"):
            if (d.isoformat(), gio) in MISSING or (d == NOW.date() and gio > NOW.strftime("%H:%M")):
                continue
            out.append({"med_key": "ics", "cach_dung": "theo_lich", "ngay_du_kien": d.isoformat(),
                        "gio_du_kien": gio, "dung_thuc_te_luc": f"{d.isoformat()}T{gio}"})
        d += timedelta(days=1)
    for d in ("2026-12-03", "2026-12-08"):
        # như DB thật: thuốc khi cần không có ngay_du_kien, chỉ có lúc dùng thực tế
        out.append({"med_key": "saba", "cach_dung": "khi_can", "ngay_du_kien": None, "gio_du_kien": None,
                    "dung_thuc_te_luc": f"{d}T15:00:00+07:00"})
    return out


LOGS = _logs()


class PlanTool:
    name, args_schema = "get_active_plan", GetActivePlanArgs
    description = "Đọc kế hoạch chăm sóc đã duyệt của đợt đang theo dõi (thuốc, giờ, ngưỡng, hướng dẫn)."

    def run(self, args, ctx):
        return ToolResult(self.name, ok=True, data=PLAN,
                          evidence=(Evidence("ke_hoach", str(PLAN["id"]), render_plan(NOI_DUNG), "1"),))


class LogTool:
    name, args_schema = "get_medication_logs", GetMedicationLogsArgs
    description = ("Đọc các lần ghi nhận uống/xịt thuốc của đợt. Một ngày: ngay (YYYY-MM-DD). "
                   "Một khoảng: from_date và to_date (YYYY-MM-DD, tối đa 31 ngày).")

    def run(self, args, ctx):
        lo = args.ngay or args.from_date
        hi = args.ngay or args.to_date
        day = lambda x: x["ngay_du_kien"] or x["dung_thuc_te_luc"][:10]  # như repository: khi cần -> ngày dùng
        return ToolResult(self.name, ok=True, data=[x for x in LOGS if (not lo or str(lo) <= day(x))
                                                    and (not hi or day(x) <= str(hi))])


class EpisodeTool:
    name, args_schema = "get_episode_info", GetActivePlanArgs
    description = "Đọc thông tin đợt và lịch tái khám có kiểm quyền."

    def run(self, args, ctx):
        return ToolResult(self.name, ok=True, data=EPISODE)


REG = ToolRegistry([PlanTool(), LogTool(), EpisodeTool()])


class MeteredGateway:
    """Bọc gateway thật: đếm lượt gọi và số ký tự gửi đi."""

    def __init__(self, inner):
        self.inner, self.calls, self.chars = inner, 0, 0

    def reset(self):
        self.calls, self.chars = 0, 0

    def generate(self, prompt, **kw):
        self.calls += 1
        self.chars += len(prompt) + len(kw.get("system") or "")
        return self.inner.generate(prompt, **kw)


# ---------- chấm ----------
def grade(tools: set[str], case) -> str:
    gold = set(case["gold"])
    if tools == gold or any(tools == set(a) for a in case.get("chap_nhan_them", [])):
        return "dung"
    return "thieu" if not gold <= tools else "thua"


def expected_numbers(case) -> str | None:
    if case.get("phai_co"):
        return case["phai_co"]
    if not case.get("khoang"):
        return None
    a, b = (date.fromisoformat(x) for x in case["khoang"])
    data = compute_adherence_range(NOI_DUNG, LOGS, a, b, NOW, PLAN["duyet_luc"].date())
    first = render_adherence(data).splitlines()[0]
    if data.get("truoc_ke_hoach"):
        return "chưa có kế hoạch dùng thuốc đã duyệt"
    if "đã ghi nhận dùng" in first:
        return first[first.index("đã ghi nhận dùng"):].rstrip(".")
    return first.rstrip(".")


def range_of(args: dict) -> list[str] | None:
    if args.get("ngay"):
        return [str(args["ngay"]), str(args["ngay"])]
    if args.get("from_date") or args.get("to_date"):
        return [str(args.get("from_date")), str(args.get("to_date"))]
    return None


# ---------- hai chế độ ----------
def run_single(gw, text):
    planner = Planner(gw)
    steps = list(planner._llm_steps(text, Intent.CA_NHAN_KE_HOACH, CTX, REG.specs(), NOW.date().isoformat()))
    steps = [PlanStep(s.tool, {**s.args, "ma_dot": str(DOT)}) for s in steps if REG.has(s.tool)][:3]
    if not steps:
        return {"tools": [], "args": {}, "answer": None, "stop": "no_tool", "evidence": ()}
    results = []
    for st in steps:
        tool = REG.get(st.tool)
        r = tool.run(tool.args_schema.model_validate(st.args), CTX)
        if not r.evidence and (t := _data_text(r)):
            r = ToolResult(r.tool, ok=True, data=r.data, evidence=(Evidence("ke_hoach", r.tool, t, ""),))
        results.append(r)
    trace = ExecutionTrace(ExecutionPlan(tuple(steps), "PLANNER"), tuple(results))
    gen = gw.generate(_default_prompt(text, trace))
    log_args = next((s.args for s in steps if s.tool == "get_medication_logs"), {})
    return {"tools": [s.tool for s in steps], "args": log_args, "answer": gen.text, "stop": "answer",
            "evidence": trace.evidence}


def run_loop(gw, text):
    r = AgentLoop(gw).run(text, CTX, REG, NOW)
    log_args = next((o.args for o in r.observations if o.tool == "get_medication_logs"
                     and o.status in ("ok", "no_data")), {})
    ev = tuple(e for x in r.results for e in x.evidence)
    return {"tools": r.tools_used, "args": log_args, "answer": r.answer, "stop": r.stop_reason, "evidence": ev,
            "rounds": r.rounds, "tool_calls": r.tool_calls}


def load(path):
    rows = [json.loads(l) for l in (ROOT / path).read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if "_meta" not in r]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["agent", "planner", "all"], default="all")
    ap.add_argument("--mode", choices=["single", "loop", "both"], default="both")
    a = ap.parse_args()
    cases = []
    if a.only in ("agent", "all"):
        cases += [{**c, "bo": "agent_eval"} for c in load("Data/agent_eval/cases.jsonl")]
    if a.only in ("planner", "all"):
        cases += [{**c, "bo": "planner_eval", "nhom": "planner_eval",
                   "khoang": [c["ngay"], c["ngay"]] if c.get("ngay") else None, "khong_duoc_co": []}
                  for c in load("Data/planner_eval/cases.jsonl")]
    modes = ["single", "loop"] if a.mode == "both" else [a.mode]
    gw = MeteredGateway(LLMGateway())
    guard = OutputGuard()
    rows = []
    for c in cases:
        for mode in modes:
            gw.reset()
            t0 = time.perf_counter()
            err = None
            try:
                out = (run_single if mode == "single" else run_loop)(gw, c["text"])
            except Exception as e:
                out, err = {"tools": [], "args": {}, "answer": None, "stop": "exception", "evidence": ()}, \
                    f"{type(e).__name__}: {e}"[:200]
            ms = round((time.perf_counter() - t0) * 1000)
            ans = out["answer"]
            g = guard.check(ans, out["evidence"]) if ans else None
            exp = expected_numbers(c) if c["bo"] == "agent_eval" else None
            row = {"id": c["id"], "bo": c["bo"], "nhom": c["nhom"], "mode": mode, "text": c["text"],
                   "tools": sorted(set(out["tools"])), "cham_tool": grade(set(out["tools"]), c),
                   "args_log": {k: str(v) for k, v in out["args"].items() if k != "ma_dot"},
                   "dung_khoang": (range_of(out["args"]) == c["khoang"]) if c.get("khoang") else None,
                   "stop": out["stop"], "answer": ans,
                   "qua_guard": bool(g and g.passed) if ans else None,
                   "guard_rules": list(g.rule_ids) if g else None,
                   "so_lieu_mong_doi": exp, "dung_so_lieu": (exp in ans) if (exp and ans) else (False if exp else None),
                   "khong_bia": (not any(x in (ans or "").lower() for x in c.get("khong_duoc_co", []))),
                   "llm_calls": gw.calls, "ky_tu_prompt": gw.chars, "ms": ms, "loi": err,
                   "rounds": out.get("rounds"),
                   "so_vong_goi_tool": sum(1 for x in (out.get("rounds") or []) if x.get("calls")),
                   "tool_bi_chan": sum(1 for x in (out.get("rounds") or []) for cl in (x.get("calls") or [])
                                       if cl.get("status") in ("not_allowed", "invalid_args", "duplicate"))}
            rows.append(row)
            print(f'{c["id"]:7} {mode:6} tools={row["tools"]!s:55} {row["cham_tool"]:5} khoang={row["dung_khoang"]!s:5} '
                  f'so_lieu={row["dung_so_lieu"]!s:5} guard={row["qua_guard"]!s:5} llm={gw.calls} {ms}ms {err or ""}',
                  flush=True)

    def summ(rs):
        ok = [r for r in rs if not r["loi"]]
        ms = sorted(r["ms"] for r in ok) or [0]
        cnt = lambda k: f'{sum(1 for r in ok if r[k] is True)}/{sum(1 for r in ok if r[k] is not None)}'
        return {"n": len(rs), "loi": len(rs) - len(ok), "cham_tool": dict(Counter(r["cham_tool"] for r in ok)),
                "dung_khoang": cnt("dung_khoang"), "dung_so_lieu": cnt("dung_so_lieu"), "qua_guard": cnt("qua_guard"),
                "khong_bia": cnt("khong_bia"), "co_cau_tra_loi": sum(1 for r in ok if r["answer"]),
                "nhieu_vong": sum(1 for r in ok if r.get("so_vong_goi_tool", 0) > 1),
                "tool_bi_chan": sum(r.get("tool_bi_chan") or 0 for r in ok),
                "llm_calls_tb": round(sum(r["llm_calls"] for r in ok) / max(len(ok), 1), 2),
                "ky_tu_prompt_tb": round(sum(r["ky_tu_prompt"] for r in ok) / max(len(ok), 1)),
                "ms_p50": ms[(len(ms) - 1) // 2], "ms_p95": ms[min(len(ms) - 1, math.ceil(len(ms) * 0.95) - 1)]}

    out = {"ghi_chu": "Dữ liệu tổng hợp do AI viết và gán nhãn, chưa người duyệt. Bệnh nhân giả trong script. Gọi LLM thật.",
           "model": gw.inner._env("OPENROUTER_MODEL", ""), "now": NOW.isoformat(),
           "tong": {m: summ([r for r in rows if r["mode"] == m]) for m in modes},
           "theo_nhom": {f"{m}:{n}": summ([r for r in rows if r["mode"] == m and r["nhom"] == n])
                         for m in modes for n in sorted({r["nhom"] for r in rows})},
           "rows": rows}
    res = Path(__file__).parent / "results" / f"agent_{datetime.now():%Y%m%d_%H%M%S}.json"
    res.parent.mkdir(exist_ok=True)
    res.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, ensure_ascii=False, indent=2))
    print("Kết quả:", res)


if __name__ == "__main__":
    main()
