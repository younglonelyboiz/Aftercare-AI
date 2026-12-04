from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.core.errors import Forbidden, NotFound
from src.core.security import AuthContext
from src.modules.notifications import repository as repo
from src.modules.notifications import service


def test_mark_read_permissions(monkeypatch):
    owner = uuid4()
    n = SimpleNamespace(ma=uuid4(), nguoi_nhan=owner, da_doc_luc=None, loai="nhac_thuoc", noi_dung="x",
                        du_kien_gui=datetime.now(timezone.utc), trang_thai="DA_GUI", ma_dot=None)
    monkeypatch.setattr(repo, "get", lambda s, ma: n if ma == n.ma else None)
    s = SimpleNamespace(flush=lambda: None)
    with pytest.raises(Forbidden):
        service.mark_read(AuthContext(user_id=uuid4(), role="benh_nhan"), n.ma, session=s)
    with pytest.raises(NotFound):
        service.mark_read(AuthContext(user_id=owner, role="benh_nhan"), uuid4(), session=s)
    assert service.mark_read(AuthContext(user_id=owner, role="benh_nhan"), n.ma, session=s)["da_doc_luc"] is not None


def test_create_idempotent(monkeypatch):
    store = {}
    monkeypatch.setattr(repo, "get_by_key", lambda s, k: store.get(k))

    def add(s, **kw):
        store[kw["khoa_chong_trung"]] = SimpleNamespace(ma=uuid4(), da_doc_luc=None, **kw)
        return store[kw["khoa_chong_trung"]]
    monkeypatch.setattr(repo, "add", add)
    kw = dict(nguoi_nhan=uuid4(), loai="nhac_thuoc", noi_dung="x", du_kien_gui=datetime.now(timezone.utc), khoa="k1")
    a, b = service.create(None, **kw), service.create(None, **kw)
    assert a["ma"] == b["ma"] and len(store) == 1


def test_cancel_pending(monkeypatch):
    calls = []
    monkeypatch.setattr(repo, "cancel_pending", lambda s, **kw: calls.append(kw) or 3)
    assert service.cancel_pending(None, "nhac:abc:") == 3
    assert service.cancel_pending_for_episode(None, uuid4()) == 3
    assert calls[0] == {"khoa_prefix": "nhac:abc:"} and "ma_dot" in calls[1]
    with pytest.raises(ValueError):                      # tiền tố rỗng sẽ hủy hết
        service.cancel_pending(None, "")
