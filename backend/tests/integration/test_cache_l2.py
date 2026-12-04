"""L2 PgSemanticCache trên DB aftercare_rebuild_test với embed giả (vector cố định)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from src.core.db import get_session_factory
from src.modules.cache.l2_pgvector import PgSemanticCache
from src.modules.cache.models import QueryCacheEntry
from src.modules.cache.schemas import CacheEntry
from src.modules.cache.service import normalize, purge_expired

DIM = 1024


def vec(*head):
    v = [0.0] * DIM
    for i, x in enumerate(head):
        v[i] = x
    return v


POS = "Cách vệ sinh buồng đệm spacer như thế nào?"
PARA = "Vệ sinh buồng đệm spacer ra sao?"
NEG = "Thuốc trong đơn của tôi còn mấy nhát?"  # câu mẫu âm / cá nhân

RULES = {
    "whitelist": {"max_tokens": 200, "margin": 0.0, "positive_examples": ["pos"],
                  "negative_examples": ["neg"], "personal_patterns": []},
    "guard": {"entities": {"spacer": ["spacer"]}, "actions": {}, "question_classes": {}},
}
VECS = {
    "pos": vec(1, 0, 0), "neg": vec(0, 1, 0),
    POS: vec(1, 0.0, 0), PARA: vec(0.95, 0.05, 0.0),
    "Cách bảo quản spacer như thế nào?": vec(0.2, 0.0, 1.0),
    NEG: vec(0.1, 1.0, 0.0),
}


def make_cache(**kw):
    return PgSemanticCache(session_factory=get_session_factory(), embed=lambda t: VECS[t], rules=RULES, **kw)


def test_put_get_hit_miss_and_invalidate():
    c = make_cache()
    q = normalize(POS, "kien_thuc", {"guard": "v1"})
    c.put(CacheEntry(q, "tra loi spacer", ({"chunk": "c1"},), {"chunks": {"DOC9": ["c1"]}}))

    hit = c.get(normalize(PARA, "kien_thuc", {"guard": "v1"}))
    assert hit is not None and hit.layer == "L2" and hit.response == "tra loi spacer"
    assert hit.citations == ({"chunk": "c1"},) and hit.score >= 0.82
    assert c.embedding_of(normalize(PARA, "kien_thuc", {"guard": "v1"})) is not None

    # khác intent / khác versions -> MISS
    assert c.get(normalize(PARA, "khac", {"guard": "v1"})) is None
    assert c.get(normalize(PARA, "kien_thuc", {"guard": "v2"})) is None
    # cosine thấp -> MISS
    assert c.get(normalize("Cách bảo quản spacer như thế nào?", "kien_thuc", {"guard": "v1"})) is None
    # ngoài whitelist (margin âm) -> MISS, và không được ghi
    assert c.get(normalize(NEG, "kien_thuc", {"guard": "v1"})) is None
    c.put(CacheEntry(normalize(NEG, "kien_thuc", {"guard": "v1"}), "x", (), {}))
    with get_session_factory()() as s:
        assert len(s.scalars(select(QueryCacheEntry)).all()) == 1

    c.invalidate_document("DOC9")
    assert c.get(normalize(PARA, "kien_thuc", {"guard": "v1"})) is None


def test_expired_not_served_and_purged():
    c = make_cache()
    q = normalize(POS, "kien_thuc")
    c.put(CacheEntry(q, "r", (), {"documents": ["D"]}))
    sf = get_session_factory()
    with sf() as s:
        s.execute(update(QueryCacheEntry).values(het_han_luc=datetime.now(timezone.utc) - timedelta(minutes=1)))
        s.commit()
    assert c.get(normalize(PARA, "kien_thuc")) is None
    with sf() as s:
        assert purge_expired(s) == 1
        s.commit()


def test_infra_error_returns_none():
    def boom():
        raise RuntimeError("db down")

    c = PgSemanticCache(session_factory=boom, embed=lambda t: VECS[t], rules=RULES)
    assert c.get(normalize(PARA, "kien_thuc")) is None
    c.put(CacheEntry(normalize(POS, "kien_thuc"), "r", (), {}))
    c.invalidate_document("D")
