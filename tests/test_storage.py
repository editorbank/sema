import time
from app.storage.memory import MemoryStorage

def test_expired_get_returns_none():
    s = MemoryStorage(100)
    s.put("sid1", "subj", "meta", time.monotonic(), 0.01)
    time.sleep(0.02)
    assert s.get("sid1") is None

def test_lru_eviction():
    s = MemoryStorage(2)
    s.put("a", "s1", "", time.monotonic(), 3600)
    s.put("b", "s2", "", time.monotonic(), 3600)
    s.get("a")  # a становится свежей
    s.put("c", "s3", "", time.monotonic(), 3600)  # вытесняется b
    assert s.get("b") is None
    assert s.get("a") is not None
