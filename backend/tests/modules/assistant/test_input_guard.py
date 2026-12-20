"""A12: kết hợp LLM intent + lưới cờ đỏ tất định (rủi ro chỉ tăng)."""
import json
import uuid

import pytest

from src.core.security import AuthContext
from src.modules.assistant.guards.input_guard import InputGuard, clean_extraction
from src.modules.assistant.guards.red_flags import detect
from src.modules.assistant.schemas import Generation, Intent

CTX = AuthContext(uuid.uuid4(), "benh_nhan", uuid.uuid4(), uuid.uuid4())


class NoPolicy:
    def check(self, text):
        return ()


class FakeLLM:
    def __init__(self, reply=None, exc=None):
        self.reply, self.exc = reply, exc

    def generate(self, prompt, **kw):
        if self.exc:
            raise self.exc
        return Generation(text=self.reply if isinstance(self.reply, str) else json.dumps(self.reply), model="fake")


def guard(reply=None, exc=None):
    return InputGuard(NoPolicy(), FakeLLM(reply, exc))


def test_llm_khan_cap():
    r = guard({"intent": "khan_cap"}).classify("thở k nổi", CTX)
    assert r.intent == Intent.KHAN_CAP and r.is_emergency


def test_co_do_ma_llm_bao_kien_thuc_khong_ly_do_thi_nang_len_khan():
    r = guard({"intent": "kien_thuc_chung", "khong_khan_vi": None}).classify("môi tím tái rồi", CTX)
    assert r.intent == Intent.KHAN_CAP and "thieu_oxy" in r.red_flags


@pytest.mark.parametrize("reason,text", [
    ("gia_dinh", "nếu bị tím môi thì phải làm sao?"),
    ("phu_dinh", "hôm nay ko tím môi, ko lơ mơ"),
    ("qua_khu", "tháng trước tôi bị tím môi phải vô viện, giờ ổn rồi"),
])
def test_co_do_nhung_llm_neu_ly_do_hop_le_thi_giu_intent(reason, text):
    intent = "kien_thuc_chung" if reason == "gia_dinh" else "bao_trieu_chung"
    r = guard({"intent": intent, "khong_khan_vi": reason}).classify(text, CTX)
    assert r.intent == Intent(intent) and not r.is_emergency


def test_ly_do_la_khong_duoc_chap_nhan():
    r = guard({"intent": "kien_thuc_chung", "khong_khan_vi": "vi_toi_thich"}).classify("môi tím", CTX)
    assert r.intent == Intent.KHAN_CAP


@pytest.mark.parametrize("exc,reply", [(TimeoutError(), None), (None, "xin lỗi tôi không hiểu"),
                                       (None, {"intent": "khong_ton_tai"})])
def test_llm_loi_co_co_do_thi_khan_cap(exc, reply):
    r = guard(reply, exc).classify("xịt ventolin rồi mà vẫn khó thở", CTX)
    assert r.intent == Intent.KHAN_CAP and not r.degraded


def test_llm_loi_khong_co_do_thi_degraded():
    r = guard(exc=TimeoutError()).classify("PEF là gì", CTX)
    assert r.degraded and not r.is_emergency


def test_json_trong_code_fence_va_keywords_loc():
    r = guard('```json\n{"intent": "ca_nhan_ke_hoach", "task_keywords": ["thuoc", "Lịch Hôm Nay", "lich_hom_nay"]}\n```'
              ).classify("tối nay uống thuốc gì", CTX)
    assert r.intent == Intent.CA_NHAN_KE_HOACH and r.task_keywords == ("thuoc", "lich_hom_nay")


def test_trich_xuat_bo_truong_la_va_sai_mien():
    du_lieu, dropped = clean_extraction({"pef": 280, "spo2": 140, "tim_moi": "co", "kho_tho": "khi_nghi",
                                         "sot": True, "so_nhat_cat_con": 6.0})
    assert du_lieu == {"pef": 280, "kho_tho": "khi_nghi", "so_nhat_cat_con": 6}
    assert set(dropped) == {"spo2", "tim_moi", "sot"}


def test_trich_xuat_llm_loi_tra_rong():
    assert guard(exc=TimeoutError()).extract_symptoms("ho nhiều", CTX).du_lieu == {}


@pytest.mark.parametrize("text,group", [
    ("môi tím tái rồi", "thieu_oxy"), ("gọi mãi ko thưa", "y_thuc"), ("nói từng từ k nổi", "kho_tho_nang"),
    ("spo2 87%", "spo2_thap"), ("da xit 4 nhat roi ma k do", "cat_con_khong_do"),
])
def test_red_flags(text, group):
    assert group in detect(text)


@pytest.mark.parametrize("text", ["PEF là gì", "hôm nay ho nhẹ", "spo2 97%"])
def test_red_flags_khong_bao_thua(text):
    assert detect(text) == ()


# ---------- Planner LLM ----------
from src.modules.assistant.planning.planner import Planner  # noqa: E402
from src.modules.assistant.tools.registry import default_registry  # noqa: E402


def _plan(reply, intent=Intent.CA_NHAN_KE_HOACH):
    p = Planner(FakeLLM(reply))
    return p, p.plan("tối nay uống thuốc gì", intent, CTX, default_registry().specs())


def test_planner_llm_loc_tool_la_va_ghi_de_ma_dot():
    p, plan = _plan({"steps": [{"tool": "get_active_plan", "args": {"ma_dot": "bịa-ra"}},
                               {"tool": "drop_db", "args": {}},
                               {"tool": "get_active_plan", "args": {}}]})
    assert p.last_used_llm and [s.tool for s in plan.steps] == ["get_active_plan"]
    assert plan.steps[0].args["ma_dot"] == str(CTX.ma_dot)


# {"steps": []} (LLM chủ động trả rỗng) không còn rơi về rule_plan: xem test_agent_flow.test_planner_tra_rong_khong_roi_ve_rule_plan
@pytest.mark.parametrize("reply", ["không phải json", {"steps": [{"tool": "xxx"}]}])
def test_planner_llm_hong_thi_ke_hoach_rong(reply):
    """LLM hỏng / chọn tool ngoài allowlist -> kế hoạch rỗng (canned_reply + menu), không chạy get_active_plan mù."""
    p, plan = _plan(reply)
    assert not p.last_used_llm and plan.steps == ()
