"""Chạy executor TEMPLATE trên hồ sơ giả rồi cho văn bản qua OutputGuard(require_grounding=False).

Không LLM, không DB: tool giả giữ schema thật; get_active_plan trả Evidence giống tool thật
(kind="ke_hoach", text=render_plan(noi_dung)); get_episode_info và get_medication_logs không trả evidence (như code thật).
Nguồn hồ sơ:
  A. Data/executor_eval/cases.jsonl (TEMPLATE, không phải ca fallback) — có expected viết tay, so khớp số liệu.
  B. 3 kế hoạch trong Data/seeds/rebuild_seed.json × 6 giờ trong ngày × 3 kịch bản log;
     lịch tái khám lấy từ Data/patient_profiles/*.json (follow_up), giờ 08:00 tự đặt (tổng hợp).
Đo thêm thời gian executor TEMPLATE/ACTION (gồm tool giả) và OutputGuard.

Chạy từ backend/: ../venv/bin/python -m tests.eval.run_no_llm_template_guard
"""
from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

from src.core.security import AuthContext
from src.modules.assistant.executors.follow_up import GetEpisodeInfoTool
from src.modules.assistant.executors.registry import REGISTRY, compute_data, execute
from src.modules.assistant.guards.output_guard import OutputGuard, _get_policy_guard
from src.modules.assistant.schemas import Evidence, ToolResult
from src.modules.assistant.tools.get_active_plan import GetActivePlanTool, render_plan
from src.modules.assistant.tools.get_medication_logs import GetMedicationLogsTool
from src.modules.assistant.tools.registry import ToolRegistry
from tests.eval.run_executor_eval import load_cases, unexpected_numbers

ROOT = Path(__file__).resolve().parents[3]
RESULTS = Path(__file__).resolve().parent / "results"
TEMPLATES = [c for c, s in REGISTRY.items() if s.kind == "TEMPLATE"]
ACTIONS = [c for c, s in REGISTRY.items() if s.kind == "ACTION"]
CTX = AuthContext(UUID(int=1), "benh_nhan", patient_id=UUID(int=2))


class Tool:
    def __init__(self, original, case):
        self.name, self.description, self.args_schema = original.name, original.description, original.args_schema
        self.case = case

    def run(self, args, ctx):
        c = self.case
        if self.name == "get_active_plan":
            plan = {"id": "plan-synthetic", "noi_dung": c["noi_dung"], "phien_ban": 1}
            ev = Evidence(kind="ke_hoach", ref_id="plan-synthetic", text=render_plan(c["noi_dung"]), hash="1")
            return ToolResult(self.name, True, data=plan, evidence=(ev,))
        if self.name == "get_medication_logs":
            return ToolResult(self.name, True, data=c["logs"])
        return ToolResult(self.name, True, data=c["episode"])


def registry(case):
    return ToolRegistry([Tool(t, case) for t in (GetActivePlanTool(), GetMedicationLogsTool(), GetEpisodeInfoTool())])


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 4) if xs else None


def profile_cases():
    seed = json.loads((ROOT / "Data/seeds/rebuild_seed.json").read_text(encoding="utf-8"))
    profiles = {1: "patient_1_mild", 2: "patient_2_severe", 3: "patient_3_special"}
    cases = []
    for i, plan in enumerate(seed["care_plans"], 1):
        prof = json.loads((ROOT / f"Data/patient_profiles/{profiles[i]}.json").read_text(encoding="utf-8"))
        fu = prof["follow_up"]
        nd = plan["noi_dung"]
        for day in ("2026-12-10",):
            for hhmm in ("06:30", "08:00", "10:15", "20:00", "21:30", "23:50"):
                now = datetime.fromisoformat(f"{day}T{hhmm}:00+07:00")
                for scen in ("khong_log", "da_dung_het_toi_gio", "dung_mot_lieu_dau"):
                    logs = []
                    for m in nd.get("thuoc") or []:
                        if m.get("cach_dung") != "theo_lich":
                            continue
                        for g in m.get("gio") or []:
                            at = datetime.fromisoformat(f"{day}T{g}:00+07:00")
                            take = (scen == "da_dung_het_toi_gio" and at <= now) or \
                                   (scen == "dung_mot_lieu_dau" and not logs and at <= now)
                            if take:
                                logs.append({"med_key": m["med_key"], "ngay_du_kien": day, "gio_du_kien": g,
                                             "dung_thuc_te_luc": (at + timedelta(minutes=5)).isoformat()})
                    for appt in (fu["next_appointment"], "2026-12-20"):
                        episode = {"trang_thai": "dang_theo_doi", "tai_kham_luc": f"{appt}T08:00:00+07:00",
                                   "noi_tai_kham": fu["hospital"], "ghi_chu_tai_kham": "Mang theo sổ theo dõi PEF."}
                        for code in TEMPLATES:
                            if code != "lich_tai_kham_tiep_theo" and appt != fu["next_appointment"]:
                                continue
                            if code == "lich_tai_kham_tiep_theo" and scen != "khong_log":
                                continue
                            cases.append({"id": f"P{i}-{hhmm}-{scen}-{appt}-{code}", "code": code, "now": now.isoformat(),
                                          "ma_dot": plan["ma_dot"], "noi_dung": nd, "logs": logs, "episode": episode,
                                          "source": f"rebuild_seed/{profiles[i]}"})
    return cases


def invariant_ok(code, data):
    if code == "doi_chieu_thuoc_hom_nay":
        return data["tong"] == data["da_dung"] + data["chua_toi_gio"] + data["qua_gio_chua_dung"]
    return True


def main():
    guard = OutputGuard()
    policy = _get_policy_guard()
    exec_cases = [dict(c, source="executor_eval") for c in load_cases()
                  if c["code"] in TEMPLATES and "fallback_reason" not in c["expected"]]
    cases = exec_cases + profile_cases()
    rows, exec_ms, guard_ms = [], [], []
    for c in cases:
        now = datetime.fromisoformat(c["now"])
        t0 = time.perf_counter()
        res = execute(c["code"], CTX, c["ma_dot"], now, registry(c))
        exec_ms.append((time.perf_counter() - t0) * 1000)
        row = {"id": c["id"], "source": c["source"], "code": c["code"], "ok": res.ok,
               "fallback_reason": res.fallback_reason, "text": res.text, "n_evidence": len(res.evidence)}
        if res.ok:
            pure = compute_data(c["code"], c["noi_dung"], c["logs"], c["episode"], now, c["ma_dot"])
            row["data_matches_pure"] = pure == res.data
            if "expected" in c:
                row["data_matches_expected"] = res.data == c["expected"]
            row["invariant_ok"] = invariant_ok(c["code"], res.data)
            row["unexpected_numbers"] = unexpected_numbers(res.text, res.data)
            t1 = time.perf_counter()
            g = guard.check(res.text, res.evidence, require_grounding=False)
            guard_ms.append((time.perf_counter() - t1) * 1000)
            row["guard_passed"], row["guard_rules"] = g.passed, list(g.rule_ids)
            row["guard_rewritten"] = g.rewritten_text is not None
            # Luật nội dung tách khỏi điều kiện "có evidence" của OutputGuard.check
            chunks = [{"citation": "Kế hoạch điều trị đã duyệt của bạn", "content": e.text} for e in res.evidence]
            pr = policy.evaluate(res.text, chunks, require_grounding=False)
            row["policy_decision"], row["policy_rules"] = pr.decision, pr.triggered_rules
        rows.append(row)

    # thời gian ACTION (tool giả, dùng hồ sơ B đầu tiên của mỗi kế hoạch)
    act_ms = []
    for c in [x for x in cases if x["source"] != "executor_eval"][:: max(1, len(cases) // 30)]:
        for code in ACTIONS:
            t0 = time.perf_counter()
            execute(code, CTX, c["ma_dot"], datetime.fromisoformat(c["now"]), registry(c))
            act_ms.append((time.perf_counter() - t0) * 1000)

    ok = [r for r in rows if r["ok"]]
    by_code = {}
    for code in TEMPLATES:
        rc = [r for r in ok if r["code"] == code]
        by_code[code] = {"n": len(rc), "guard_passed": sum(r["guard_passed"] for r in rc),
                         "guard_rules": dict(Counter(x for r in rc for x in r["guard_rules"])),
                         "policy_fail": sum(r["policy_decision"] == "FAIL" for r in rc),
                         "policy_rules": dict(Counter(x for r in rc for x in r["policy_rules"]))}
    summary = {
        "n_cases": len(rows), "n_executor_eval": len(exec_cases), "n_profile": len(rows) - len(exec_cases),
        "executor_ok": len(ok), "executor_fail": [r for r in rows if not r["ok"]],
        "data_matches_expected": f"{sum(r.get('data_matches_expected', False) for r in ok)}/"
                                 f"{sum('data_matches_expected' in r for r in ok)}",
        "data_matches_pure": f"{sum(r['data_matches_pure'] for r in ok)}/{len(ok)}",
        "invariant_ok": f"{sum(r['invariant_ok'] for r in ok)}/{len(ok)}",
        "texts_with_unexpected_numbers": sum(bool(r["unexpected_numbers"]) for r in ok),
        "guard_check_passed": f"{sum(r['guard_passed'] for r in ok)}/{len(ok)}",
        "guard_check_rules": dict(Counter(x for r in ok for x in r["guard_rules"])),
        "policy_only_fail": f"{sum(r['policy_decision'] == 'FAIL' for r in ok)}/{len(ok)}",
        "policy_only_rules": dict(Counter(x for r in ok for x in r["policy_rules"])),
        "by_code": by_code,
    }
    out = {"meta": {"time": datetime.now().isoformat(timespec="seconds"),
                    "note": "Dữ liệu tổng hợp. guard_check = OutputGuard.check(text, evidence, require_grounding=False) "
                            "như orchestrator sẽ gọi; policy_only = OutputPolicyGuard.evaluate với evidence kế hoạch, "
                            "bỏ điều kiện NO_EVIDENCE. Thời gian executor gồm tool giả trong RAM, không DB."},
           "summary": summary,
           "latency_ms": {"executor_template": {"p50": pct(exec_ms, .5), "p95": pct(exec_ms, .95), "n": len(exec_ms)},
                          "executor_action": {"p50": pct(act_ms, .5), "p95": pct(act_ms, .95), "n": len(act_ms)},
                          "output_guard": {"p50": pct(guard_ms, .5), "p95": pct(guard_ms, .95), "n": len(guard_ms)}},
           "samples": {code: next((r["text"] for r in ok if r["code"] == code and r["source"] != "executor_eval"), None)
                       for code in TEMPLATES},
           "blocked": [r for r in ok if not r["guard_passed"]][:40],
           "rows": rows}
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"no_llm_template_guard_{datetime.now():%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path)
    print(json.dumps({k: v for k, v in summary.items() if k != "executor_fail"}, ensure_ascii=False, indent=1))
    print(out["latency_ms"])


if __name__ == "__main__":
    main()
