from __future__ import annotations

import pytest
from sqlalchemy import text

from src.modules.assistant import repository as repo
from src.modules.assistant.schemas import (CacheLayerUsed, ChatReply, Citation, Intent, PlanCacheStatus,
                                           SafetyStatus)
from tests.integration.conftest import PATIENT_AN, DOT_AN, PATIENT_MAI

pytestmark = pytest.mark.integration


def test_conversation_get_or_create(session):
    c1 = repo.get_or_create_conversation(session, None, PATIENT_AN, DOT_AN, "xin chào " * 20)
    assert len(c1.tieu_de) <= 80
    again = repo.get_or_create_conversation(session, c1.ma, PATIENT_AN, DOT_AN, "x")
    assert again.ma == c1.ma
    # hội thoại của người khác không được tái sử dụng
    other = repo.get_or_create_conversation(session, c1.ma, PATIENT_MAI, None, "y")
    assert other.ma != c1.ma
    assert [c.ma for c in repo.list_conversations(session, PATIENT_AN)] == [c1.ma]


def test_messages_order_and_enum_checks(session):
    conv = repo.get_or_create_conversation(session, None, PATIENT_AN, DOT_AN, "t")
    m1 = repo.add_user_message(session, conv.ma, "hỏi")
    assert m1.thu_tu == 1
    n = 1
    # mọi giá trị enum phải qua được CHECK constraint
    for intent in list(Intent) + [None]:
        for st in SafetyStatus:
            n += 1
            m = repo.add_reply(session, conv.ma, ChatReply(
                text="đáp", intent=intent, safety_status=st, cache_layer=list(CacheLayerUsed)[n % 4],
                plan_cache=list(PlanCacheStatus)[n % 3], citations=(Citation("c1", "tai_lieu", "sn"),),
                guard_result={"passed": True}, latency_ms=12, ai_trace_id="tr-1"))
            assert m.thu_tu == n
    msgs = repo.list_messages(session, conv.ma)
    assert [m.thu_tu for m in msgs] == list(range(1, n + 1))
    assert msgs[1].citations == [{"ref_id": "c1", "kind": "tai_lieu", "snippet": "sn"}]
    assert session.scalar(text("select count(*) from chat_messages")) == n


def test_all_cache_layers_and_plan_cache_accepted(session):
    conv = repo.get_or_create_conversation(session, None, PATIENT_AN, DOT_AN, "t")
    for cl in CacheLayerUsed:
        for pc in PlanCacheStatus:
            repo.add_reply(session, conv.ma, ChatReply(text="r", intent=Intent.KIEN_THUC_CHUNG, cache_layer=cl, plan_cache=pc))
