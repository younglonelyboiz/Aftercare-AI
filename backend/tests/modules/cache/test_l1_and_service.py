import json

from src.modules.cache.l1_redis import RedisExactCache
from src.modules.cache.schemas import CacheCandidate, CacheEntry
from src.modules.cache.service import QueryCache, normalize, purge_expired


class FakeRedis:
    def __init__(self):
        self.kv, self.sets = {}, {}

    def get(self, k):
        return self.kv.get(k)

    def set(self, k, v, ex=None):
        self.kv[k] = v

    def sadd(self, k, *v):
        self.sets.setdefault(k, set()).update(v)

    def expire(self, *_):
        pass

    def smembers(self, k):
        return self.sets.get(k, set())

    def delete(self, *ks):
        for k in ks:
            self.kv.pop(k, None)
            self.sets.pop(k, None)


class BrokenRedis:
    def __getattr__(self, name):
        def boom(*a, **k):
            raise ConnectionError("down")
        return boom


def _entry(snapshot):
    q = normalize("Cách vệ sinh spacer?", "x")
    return q, CacheEntry(q, "tra loi", ({"id": 1},), snapshot)


def test_l1_roundtrip_and_invalidate():
    r = FakeRedis()
    c = RedisExactCache(r, ttl_seconds=10)
    q, e = _entry({"chunks": {"DOC1": ["c1"]}})
    c.put(e)
    cand = c.get(q)
    assert cand.layer == "L1" and cand.response == "tra loi" and cand.citations == ({"id": 1},)
    assert "qc:doc:DOC1" in r.sets
    c.invalidate_document("DOC1")
    assert c.get(q) is None


def test_l1_documents_list_and_chunk_dicts():
    r = FakeRedis()
    c = RedisExactCache(r)
    q, e = _entry({"documents": ["A"], "chunks": [{"ma_tai_lieu": "B"}]})
    c.put(e)
    assert {"qc:doc:A", "qc:doc:B"} <= set(r.sets)


def test_l1_never_raises(monkeypatch):
    q, e = _entry({})
    c = RedisExactCache(BrokenRedis())
    c.put(e)
    assert c.get(q) is None
    c.invalidate_document("X")
    monkeypatch.setattr("src.core.redis.get_redis", lambda: None)
    assert RedisExactCache(None).get(q) is None


class Layer:
    def __init__(self, cand=None, boom=False):
        self.cand, self.boom, self.puts = cand, boom, []

    def get(self, q):
        if self.boom:
            raise RuntimeError
        return self.cand

    def put(self, e):
        self.puts.append(e)

    def invalidate_document(self, d):
        self.puts.append(d)


def _cand(layer="L1"):
    return CacheCandidate("1", layer, "r", (), {"documents": ["D"]})


def test_query_cache_disabled_is_miss():
    q, e = _entry({})
    lay = Layer(_cand())
    qc = QueryCache([lay])
    assert qc.lookup(q) is None
    qc.write(e)
    assert lay.puts == []


def test_query_cache_hit_requires_validation():
    q, _ = _entry({})
    assert QueryCache([Layer(_cand())], enabled=True).lookup(q) is None
    ok = QueryCache([Layer(_cand())], enabled=True, snapshot_validator=lambda s: True, output_check=lambda c: True)
    assert ok.lookup(q).candidate.entry_id == "1"


def test_query_cache_infra_error_falls_to_next_layer():
    q, _ = _entry({})
    qc = QueryCache([Layer(boom=True), Layer(_cand("L2"))], enabled=True,
                    snapshot_validator=lambda s: True, output_check=lambda c: True)
    assert qc.lookup(q).candidate.layer == "L2"


def test_normalized_query_keeps_raw_text():
    q = normalize("  Cách   vệ sinh spacer?  ", "x")
    assert q.raw_text == "Cách vệ sinh spacer?"


def test_purge_expired_executes_delete():
    class Res:
        rowcount = 3

    class S:
        def execute(self, stmt):
            assert "DELETE" in str(stmt).upper()
            return Res()

    assert purge_expired(S()) == 3


def test_hit_o_l2_duoc_promote_len_l1():
    from src.modules.cache.schemas import CacheCandidate
    from src.modules.cache.service import QueryCache, normalize

    class L1:
        def __init__(self): self.put_args = None
        def get(self, q): return None
        def put(self, entry, entry_id=None): self.put_args = (entry, entry_id)
        def invalidate_document(self, m): pass

    class L2:
        def get(self, q): return CacheCandidate("e9", "L2", "đáp", (), {"chunks": {"c": "h"}})
        def put(self, e): pass
        def invalidate_document(self, m): pass

    l1 = L1()
    qc = QueryCache([l1, L2()], enabled=True, snapshot_validator=lambda s: True, output_check=lambda c: True)
    hit = qc.lookup(normalize("PEF là gì", "kien_thuc_chung"))
    assert hit.candidate.layer == "L2"
    assert l1.put_args[1] == "e9" and l1.put_args[0].response == "đáp"
