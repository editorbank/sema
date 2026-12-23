"""Юнит-тесты хранилища: TTL, LRU, extend, идемпотентность."""
from __future__ import annotations

import pytest

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.storage.memory import MemoryStorage


def test_put_get_and_ttl_expiry():
    st = MemoryStorage(10)
    st.put("s1", "vasya", "m", now=100.0, ttl=60.0)
    rec = st.get("s1", now=130.0)
    assert rec["subject"] == "vasya"
    assert st.get("s1", now=161.0) is None  # истёк — удалён


def test_get_moves_lru():
    st = MemoryStorage(2)
    st.put("a", "1", "", 0.0, 100.0)
    st.put("b", "2", "", 0.0, 100.0)
    st.get("a", 1.0)  # a стал свежим
    st.put("c", "3", "", 2.0, 100.0)  # вытесняется b
    assert st.get("b", 3.0) is None
    assert st.get("a", 3.0) is not None
    assert st.get("c", 3.0) is not None


def test_put_overwrites_and_resets_created_at():
    st = MemoryStorage(10)
    st.put("s1", "old", "m1", now=0.0, ttl=50.0)
    st.put("s1", "new", "m2", now=40.0, ttl=50.0)
    rec = st.get("s1", now=80.0)
    assert rec["subject"] == "new"
    assert rec["created_at"] == 40.0


def test_extend_keeps_lru_position():
    st = MemoryStorage(2)
    st.put("a", "1", "", 0.0, 100.0)
    st.put("b", "2", "", 1.0, 100.0)
    st.extend("a", 500.0)  # позиция LRU не меняется: a остаётся старейшей
    st.put("c", "3", "", 2.0, 100.0)
    assert st.get("a", 3.0) is None  # вытеснилась a, хотя её TTL продлён
    assert st.get("b", 3.0) is not None
    assert st.get("c", 3.0) is not None


def test_delete_idempotent():
    st = MemoryStorage(10)
    st.put("s1", "x", "", 0.0, 100.0)
    st.delete("s1")
    st.delete("s1")  # нет исключения
    assert st.get("s1", 1.0) is None


def test_purge_expired_in_put_and_active_count():
    st = MemoryStorage(10)
    st.put("s1", "x", "", 0.0, 10.0)
    st.put("s2", "y", "", 5.0, 100.0)
    assert st.active_count(20.0) == 1  # s1 вытеснен при очистке


def test_lru_eviction_tie_oldest_insertion():
    st = MemoryStorage(2)
    st.put("a", "1", "", 0.0, 100.0)
    st.put("b", "2", "", 0.0, 100.0)
    st.put("c", "3", "", 1.0, 100.0)
    assert st.get("a", 2.0) is None  # при равенстве — самый старый по вставке
