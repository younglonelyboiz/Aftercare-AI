from uuid import uuid4

import pytest

from src.core.errors import Forbidden
from src.core.security import AuthContext
from src.modules.identity import policy

PATIENT, DOC = uuid4(), uuid4()


def ctx(role, **kw):
    return AuthContext(user_id=kw.pop("user_id", uuid4()), role=role, **kw)


@pytest.mark.parametrize("c,ok", [
    (ctx("benh_nhan", patient_id=PATIENT), True),
    (ctx("benh_nhan", patient_id=uuid4()), False),
    (ctx("benh_nhan"), False),
    (ctx("dieu_duong"), True),
    (ctx("bac_si", user_id=DOC), True),
    (ctx("bac_si"), False),
    (ctx("quan_tri_vien"), False),
])
def test_can_read_episode(c, ok):
    assert policy.can_read_episode(c, ma_benh_nhan=PATIENT, ma_bac_si_phu_trach=DOC) is ok


def test_only_own_patient_may_declare():
    policy.ensure_patient_owns(ctx("benh_nhan", patient_id=PATIENT), ma_benh_nhan=PATIENT)
    for bad in (ctx("dieu_duong"), ctx("bac_si", user_id=DOC), ctx("benh_nhan", patient_id=uuid4())):
        with pytest.raises(Forbidden):
            policy.ensure_patient_owns(bad, ma_benh_nhan=PATIENT)


def test_attending_doctor_and_extra():
    policy.ensure_attending_doctor(ctx("bac_si", user_id=DOC), ma_bac_si_phu_trach=DOC)
    with pytest.raises(Forbidden):
        policy.ensure_attending_doctor(ctx("bac_si"), ma_bac_si_phu_trach=DOC)
    with pytest.raises(Forbidden):
        policy.ensure_extra(ctx("dieu_duong"), "tiep_nhan")
    policy.ensure_extra(ctx("dieu_duong", quyen_bo_sung=("tiep_nhan",)), "tiep_nhan")
