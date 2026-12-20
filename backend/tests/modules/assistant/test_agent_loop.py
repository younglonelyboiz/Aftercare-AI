"""Agent loop chỉ-đọc (planning/agent.py): LLM giả theo kịch bản, tool giả dùng schema tham số thật. Không gọi LLM thật."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from types import SimpleNamespace

import pytest

from src.core.security import AuthContext
from src.modules.assistant.planning.agent import AgentLoop
from src.modules.assistant.schemas import ChatTurn, Intent, ToolResult
from src.modules.assistant.tools.base import ToolPermissionError
from src.modules.assistant.tools.get_active_plan import GetActivePlanArgs
from src.modules.assistant.tools.get_medication_logs import GetMedicationLogsArgs
from src.modules.assistant.tools.registry import ToolRegistry
from src.modules.care.service import TZ

DOT = uuid.uuid4()
CTX = AuthContext(user_id=uuid.uuid4(), role="benh_nhan", patient_id=uuid.uuid4(), ma_dot=DOT)
NOW = datetime(2026, 12, 14, 21, 0, tzinfo=TZ)  # thứ Hai
NOI_DUNG = {"thuoc": [{"med_key": "ics", "ten": "Seretide", "cach_dung": "theo_lich", "gio": ["08:00", "20:00"],
                       "lieu": "2 nhát"},
                      {"med_key": "saba", "ten": "Ventolin", "cach_dung": "khi_can", "dieu_kien": "Khi khó thở"}]}
PLAN = {"id": uuid.uuid4(), "noi_dung": NOI_DUNG, "phien_ban": 1}


def _logs_tuan_truoc():
    """Tuần 07–13/12: đủ 14 liều trừ tối 09/12 và sáng 11/12; một lần dùng cắt cơn."""
    out = []
    for d in range(7, 14):
        for gio in ("08:00", "20:00"):
            if (d, gio) in ((9, "20:00"), (11, "08:00")):
                continue
            out.append({"med_key": "ics", "cach_dung": "theo_lich", "ngay_du_kien": f"2026-12-{d:02d}",
                        "gio_du_kien": gio, "dung_thuc_te_luc": f"2026-12-{d:02d}T{gio}"})
    out.append({"med_key": "saba", "cach_dung": "khi_can", "ngay_du_kien": "2026-12-10", "gio_du_kien": None,
                "dung_thuc_te_luc": "2026-12-10T15:00"})
    return out


class Plan:
    name, description, args_schema = "get_active_plan", "kế hoạch", GetActivePlanArgs

    def __init__(self, data=PLAN, exc=None):
        self.data, self.exc, self.calls = data, exc, []

    def run(self, args, ctx):
        self.calls.append(args)
        if self.exc:
            raise self.exc
        return ToolResult(self.name, ok=True, data=self.data)


class Logs:
    name, description, args_schema = "get_medication_logs", "log thuốc", GetMedicationLogsArgs

    def __init__(self, logs=None):
        self.logs, self.calls = _logs_tuan_truoc() if logs is None else logs, []

    def run(self, args, ctx):
        self.calls.append(args)
        lo, hi = (args.ngay, args.ngay) if args.ngay else (args.from_date, args.to_date)
        return ToolResult(self.name, ok=True, data=[x for x in self.logs
                                                    if str(lo) <= x["ngay_du_kien"] <= str(hi)])


class Script:
    """LLM giả: trả lần lượt các phản hồi (dict -> JSON, Exception -> raise), ghi lại prompt."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        r = self.replies.pop(0) if self.replies else {"calls": [{"tool": "get_active_plan", "args": {}}]}
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(text=r if isinstance(r, str) else json.dumps(r, ensure_ascii=False))


def _reg(*tools):
    return ToolRegistry(list(tools or (Plan(), Logs())))


def call(tool, **args):
    return {"calls": [{"tool": tool, "args": args}]}


def test_hai_vong_quan_sat_roi_quyet_dinh_va_code_tinh_so_lieu():
    plan, logs = Plan(), Logs()
    llm = Script(call("get_active_plan"),
                 call("get_medication_logs", from_date="2026-12-07", to_date="2026-12-13"),
                 {"answer": "Từ ngày 07/12/2026 đến ngày 13/12/2026 có 14 liều thuốc theo lịch đã tới giờ, "
                            "đã ghi nhận dùng 12 liều, chưa ghi nhận 2 liều."})
    r = AgentLoop(llm).run("tuần trước tôi quên xịt ngày nào", CTX, _reg(plan, logs), NOW)
    assert r.stop_reason == "answer" and r.llm_calls == 3 and r.tool_calls == 2
    assert r.tools_used == ["get_active_plan", "get_medication_logs"]
    obs = r.observations[1].text
    assert "có 14 liều thuốc theo lịch đã tới giờ, đã ghi nhận dùng 12 liều, chưa ghi nhận 2 liều" in obs
    assert "thuốc Seretide ngày 09/12/2026 lúc 20:00" in obs and "ngày 11/12/2026 lúc 08:00" in obs
    assert "1 lần ghi nhận dùng thuốc cắt cơn" in obs
    assert len(plan.calls) == 1, "kế hoạch đã đọc ở vòng 1 được dùng lại để tính, không đọc lần hai"
    # vòng 2 thấy kết quả vòng 1; vòng 3 thấy kết quả cả hai
    assert 'status="ok"' in llm.prompts[1] and "Seretide" in llm.prompts[1]
    assert llm.prompts[2].count("<observation") == 2
    assert all(e.text in (obs, r.observations[0].text) for x in r.results for e in x.evidence)


def test_khong_co_ghi_nhan_la_no_data_va_llm_thay_status():
    llm = Script(call("get_medication_logs", ngay="2026-12-12"), {"answer": "x"})
    r = AgentLoop(llm).run("hôm kia tôi uống thuốc chưa", CTX, _reg(Plan(), Logs(logs=[])), NOW)
    assert r.observations[0].status == "no_data"
    assert 'status="no_data"' in llm.prompts[1]
    assert "đã ghi nhận dùng 0 liều, chưa ghi nhận 2 liều" in r.observations[0].text


def test_khong_neu_ngay_thi_tra_hom_nay_khong_lay_ca_dot():
    logs = Logs()
    AgentLoop(Script(call("get_medication_logs"), {"answer": "x"})).run("tôi uống thuốc chưa", CTX,
                                                                       _reg(Plan(), logs), NOW)
    assert str(logs.calls[0].ngay) == "2026-12-14"


def test_ma_dot_luon_lay_tu_phien():
    plan = Plan()
    AgentLoop(Script(call("get_active_plan", ma_dot=str(uuid.uuid4())), {"answer": "x"})).run(
        "q", CTX, _reg(plan, Logs()), NOW)
    assert plan.calls[0].ma_dot == DOT


def test_tool_ngoai_allowlist_khong_chay_va_bao_lai_cho_llm():
    llm = Script(call("delete_logs"), {"calls": []})
    r = AgentLoop(llm).run("q", CTX, _reg(), NOW)
    assert r.tool_calls == 0 and r.stop_reason == "no_tool"
    assert 'status="not_allowed"' in llm.prompts[1]


def test_chan_goi_trung_cung_tham_so():
    plan = Plan()
    llm = Script(call("get_active_plan"), call("get_active_plan"), {"answer": "x"})
    r = AgentLoop(llm).run("q", CTX, _reg(plan, Logs()), NOW)
    assert len(plan.calls) == 1 and r.observations[-1].status == "duplicate"
    assert r.observations[-1] not in r.results


def test_tham_so_sai_la_invalid_args_khong_tinh_ngan_sach():
    logs = Logs()
    llm = Script(call("get_medication_logs", from_date="2026-12-13", to_date="2026-12-07"),
                 call("get_medication_logs", from_date="2026-12-07", to_date="2026-12-13"), {"answer": "x"})
    r = AgentLoop(llm).run("q", CTX, _reg(Plan(), logs), NOW)
    assert 'status="invalid_args"' in llm.prompts[1]
    assert r.tool_calls == 1 and len(logs.calls) == 1 and r.stop_reason == "answer"


def test_het_ngan_sach_thi_dung():
    llm = Script(call("get_active_plan"), call("get_medication_logs", ngay="2026-12-14"),
                 call("get_medication_logs", ngay="2026-12-13"), call("get_medication_logs", ngay="2026-12-12"),
                 call("get_medication_logs", ngay="2026-12-11"))
    r = AgentLoop(llm).run("q", CTX, _reg(), NOW)
    assert r.tool_calls == 3 and r.stop_reason == "budget" and r.answer is None
    assert "Đã hết lượt gọi công cụ" in llm.prompts[-1]


@pytest.mark.parametrize("reply", [RuntimeError("timeout"), "không phải json", {"foo": 1}])
def test_llm_loi_thi_dung(reply):
    r = AgentLoop(Script(reply)).run("q", CTX, _reg(), NOW)
    assert r.stop_reason == "llm_error" and r.tool_calls == 0


def test_tu_choi_quyen_thi_dung_khong_thu_tool_khac():
    logs = Logs()
    llm = Script({"calls": [{"tool": "get_active_plan", "args": {}}, {"tool": "get_medication_logs", "args": {}}]})
    r = AgentLoop(llm).run("q", CTX, _reg(Plan(exc=ToolPermissionError("x")), logs), NOW)
    assert r.stop_reason == "forbidden" and logs.calls == []


def test_tool_loi_ky_thuat_khong_coi_la_rong():
    r = AgentLoop(Script(call("get_active_plan"))).run("q", CTX, _reg(Plan(exc=RuntimeError("db")), Logs()), NOW)
    assert r.stop_reason == "tool_error" and r.results == []


def test_tra_loi_khi_chua_doc_du_lieu_bi_bo():
    r = AgentLoop(Script({"answer": "Bác sĩ của bạn là ..."})).run("bác sĩ tôi là ai", CTX, _reg(), NOW)
    assert r.stop_reason == "no_tool" and r.answer is None


# ---------- nối vào orchestrator ----------

def test_orchestrator_agent_soan_cau_roi_qua_output_guard_khong_goi_generate():
    from tests.modules.assistant.test_agent_flow import RecordingGuard, RecordingSeeds, ask
    from tests.modules.assistant.test_graph import make

    plan, logs = Plan(), Logs()
    llm = Script(call("get_active_plan"), {"answer": "Thuốc Seretide được dùng 2 nhát mỗi lần theo lịch lúc 08:00 và 20:00."})
    guard = RecordingGuard()
    o, d, search = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(), extra_tools=(plan, logs),
                        agent=AgentLoop(llm), clock=lambda: NOW)
    d.output_guard = guard
    o = type(o)(d)
    r = ask(o, "thuốc của tôi uống lúc nào trong ngày")
    assert d.gateway.calls == 0, "agent soạn câu, không gọi generate_answer"
    assert guard.calls == [True], "output_guard đầy đủ (giữ OUT-GROUNDING)"
    assert search.calls == 0 and "Seretide" in r.text
    assert r.guard_result["planner"]["source"] == "AGENT" and r.guard_result["planner"]["stop_reason"] == "answer"
    assert r.suggestions, "luôn kèm menu nút gợi ý"


def test_orchestrator_agent_dung_khac_answer_thi_canned_kem_menu():
    from tests.modules.assistant.test_agent_flow import RecordingSeeds, ask
    from tests.modules.assistant.test_graph import make

    o, d, _ = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(), extra_tools=(Plan(), Logs()),
                   agent=AgentLoop(Script({"calls": []})), clock=lambda: NOW)
    r = ask(o, "bác sĩ phụ trách tôi là ai")
    assert d.gateway.calls == 0 and r.suggestions
    assert r.guard_result["planner"]["stop_reason"] == "no_tool"


def test_khong_dem_lieu_truoc_ngay_duyet_ke_hoach():
    plan = Plan(data={**PLAN, "duyet_luc": datetime(2026, 11, 30, 9, 0, tzinfo=TZ)})
    llm = Script(call("get_medication_logs", from_date="2026-10-01", to_date="2026-10-31"), {"answer": "x"})
    r = AgentLoop(llm).run("tháng 10 tôi có quên thuốc không", CTX, _reg(plan, Logs()), NOW)
    assert r.observations[0].status == "no_data"
    assert "chưa có kế hoạch dùng thuốc đã duyệt" in r.observations[0].text
    assert "chưa ghi nhận" not in r.observations[0].text


def test_dem_thuoc_khi_can_theo_ngay_dung_thuc_te():
    from src.modules.assistant.executors.medication import compute_adherence_range
    from datetime import date as d_
    logs = [{"med_key": "saba", "cach_dung": "khi_can", "ngay_du_kien": None, "gio_du_kien": None,
             "dung_thuc_te_luc": datetime(2026, 12, 9, 18, 0, tzinfo=TZ)},
            {"med_key": "saba", "cach_dung": "khi_can", "ngay_du_kien": None, "gio_du_kien": None,
             "dung_thuc_te_luc": "2026-12-01T10:00:00+07:00"}]
    data = compute_adherence_range(NOI_DUNG, logs, d_(2026, 12, 7), d_(2026, 12, 13), NOW)
    assert data["lan_dung_khi_can"] == 1


def test_khoang_qua_dai_rut_ve_31_ngay_gan_nhat_va_noi_ro():
    logs = Logs()
    llm = Script(call("get_medication_logs", from_date="2026-09-15", to_date="2026-12-14"), {"answer": "x"})
    r = AgentLoop(llm).run("từ lúc bắt đầu theo dõi tôi có bỏ liều nào không", CTX, _reg(Plan(), logs), NOW)
    assert r.observations[0].status == "ok" and r.observations[0].args["from_date"] == "2026-11-14"
    assert r.observations[0].text.startswith("Hệ thống chỉ tra tối đa 31 ngày gần nhất.")
    assert r.results[0].evidence[0].text == r.observations[0].text, "câu báo rút khoảng cũng là câu nguồn"


def test_ngay_khong_ton_tai_van_la_invalid_args():
    llm = Script(call("get_medication_logs", from_date="2026-11-31", to_date="2026-12-14"), {"calls": []})
    r = AgentLoop(llm).run("từ 31/11 tới nay", CTX, _reg(Plan(), Logs()), NOW)
    assert r.observations[0].status == "invalid_args" and r.stop_reason == "no_tool"


# ---------- thao tác web (planning/web_actions.py) ----------

def test_mo_trang_dung_vong_lap_khong_goi_tool_doc():
    plan = Plan()
    r = AgentLoop(Script(call("thao_tac_web", loai="mo_trang", tab="history"))).run("mở lịch sử", CTX, _reg(plan), NOW)
    assert r.stop_reason == "action" and r.action.tab == "history" and r.tool_calls == 0 and plan.calls == []


def test_thao_tac_sai_tham_so_bao_lai_de_agent_sua():
    llm = Script(call("thao_tac_web", loai="mo_trang", tab="admin"), call("thao_tac_web", loai="mo_trang", tab="plan"))
    r = AgentLoop(llm).run("mở trang quản trị", CTX, _reg(), NOW)
    assert 'status="invalid_args"' in llm.prompts[1] and r.stop_reason == "action" and r.action.tab == "plan"


@pytest.mark.parametrize("args", [
    {"loai": "goi_api", "endpoint": "/episodes/x/medications"},       # loại lạ
    {"loai": "dien_checkin", "pef": 5000},                            # ngoài khoảng
    {"loai": "dien_checkin", "spo2": 99, "trieu_chung": ["kho_tho_nang"]},  # khó thở nặng không điền sẵn
    {"loai": "xac_nhan_uong_thuoc", "items": [{"med_key": "ics"}]},    # LLM không được tự nêu liều
])
def test_tham_so_ngoai_danh_sach_bi_tu_choi(args):
    r = AgentLoop(Script(call("thao_tac_web", **args), {"calls": []})).run("q", CTX, _reg(), NOW)
    assert r.action is None and r.observations[0].status == "invalid_args"


def test_tat_web_actions_thi_thao_tac_la_not_allowed():
    llm = Script(call("thao_tac_web", loai="mo_trang", tab="plan"), {"calls": []})
    r = AgentLoop(llm, web_actions=False).run("mở kế hoạch", CTX, _reg(), NOW)
    assert r.action is None and 'status="not_allowed"' in llm.prompts[1]
    assert "- thao_tac_web:" not in AgentLoop(llm, web_actions=False)._system(_reg(), NOW.date())


def _orch(llm, run_task=None):
    from tests.modules.assistant.test_agent_flow import FakeExecutor, RecordingGuard, RecordingSeeds
    from tests.modules.assistant.test_graph import make

    o, d, search = make(Intent.CA_NHAN_KE_HOACH, seeds=RecordingSeeds(), extra_tools=(Plan(), Logs()),
                        agent=AgentLoop(llm), clock=lambda: NOW, run_task=run_task or FakeExecutor())
    d.output_guard = RecordingGuard()
    return type(o)(d), d


def test_orchestrator_mo_trang_tra_the_tu_mo_khong_qua_guard():
    from tests.modules.assistant.test_agent_flow import ask

    o, d = _orch(Script(call("thao_tac_web", loai="mo_trang", tab="plan")))
    r = ask(o, "mở giúp tôi trang đơn thuốc")
    assert r.action_card == {"type": "navigate", "code": "navigate:plan", "tab": "plan",
                             "label": "Mở Kế hoạch điều trị", "auto": True}
    assert r.text == "Mình đã mở trang Kế hoạch điều trị cho bạn." and d.output_guard.calls == []
    assert r.guard_result["planner"]["stop_reason"] == "action" and not r.suggestions


def test_orchestrator_dien_checkin_chi_dien_san_khong_ghi():
    from tests.modules.assistant.test_agent_flow import ask

    o, d = _orch(Script(call("thao_tac_web", loai="dien_checkin", pef=350, trieu_chung=["thuc_giac_dem"])))
    r = ask(o, "check-in giúp tôi, PEF 350, đêm qua thức giấc")
    assert r.action_card["type"] == "dien_checkin" and r.action_card["auto"] is True
    assert r.action_card["prefill"] == {"pef": 350, "symptoms": {"nightWaking": True}}
    assert "PEF 350 L/phút, thức giấc ban đêm" in r.text and "bấm Gửi" in r.text


def test_orchestrator_xac_nhan_thuoc_lieu_do_executor_tinh():
    from tests.modules.assistant.test_agent_flow import FakeExecutor, ask

    ex = FakeExecutor()
    o, d = _orch(Script(call("thao_tac_web", loai="xac_nhan_uong_thuoc")), run_task=ex)
    r = ask(o, "ghi nhận giúp tôi là đã xịt thuốc sáng nay")
    assert ex.calls == ["xac_nhan_uong_thuoc"]
    assert r.action_card["type"] == "xac_nhan_uong_thuoc" and r.action_card["items"][0]["ten"] == "Thuốc thử"
    assert "auto" not in r.action_card, "thẻ ghi dữ liệu không tự chạy: bệnh nhân phải bấm"
