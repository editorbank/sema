"""TTL+LRU кэш в памяти: OrderedDict + heapq с ленивой инвалидацией.

- OrderedDict — очередь LRU: свежие записи в хвосте, вытеснение через
  popitem(last=False) — «наименее используемый, при равенстве самый старый».
- heapq по expires_at — сублинейная очистка истёкших: вершина кучи либо
  реально истёкшая запись, либо «мусор» (устаревшая пара после extend,
  удалённая forget-ом запись), который выбрасывается без обращения к данным.
"""
from __future__ import annotations

import heapq
from collections import OrderedDict
from typing import Any, Mapping

from .base import Storage


class MemoryStorage(Storage):
    def __init__(self, max_size: int) -> None:
        self._max = max_size
        self._data: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._heap: list[tuple[float, str]] = []

    def _purge_expired(self, now: float) -> None:
        while self._heap:
            exp, sid = self._heap[0]
            rec = self._data.get(sid)
            if rec is not None and rec["expires_at"] > exp:
                heapq.heappop(self._heap)  # устаревшая пара после extend
                continue
            if rec is not None and rec["expires_at"] > now:
                break  # живая запись с более поздним истечением
            heapq.heappop(self._heap)
            if rec is not None:
                del self._data[sid]  # истёкшая

    def put(self, sid: str, subject: str, meta: str, now: float, ttl: float) -> None:
        self._purge_expired(now)
        if sid in self._data:
            del self._data[sid]
        elif len(self._data) >= self._max:
            self._data.popitem(last=False)
        self._data[sid] = {
            "subject": subject,
            "meta": meta,
            "created_at": now,
            "expires_at": now + ttl,
        }
        heapq.heappush(self._heap, (now + ttl, sid))

    def get(self, sid: str, now: float) -> Mapping[str, Any] | None:
        rec = self._data.get(sid)
        if rec is None:
            return None
        if rec["expires_at"] <= now:
            del self._data[sid]
            return None
        self._data.move_to_end(sid)
        return rec

    def extend(self, sid: str, expires_at: float) -> bool:
        rec = self._data.get(sid)
        if rec is None:
            return False
        rec["expires_at"] = expires_at
        heapq.heappush(self._heap, (expires_at, sid))
        return True

    def delete(self, sid: str) -> None:
        self._data.pop(sid, None)

    def active_count(self, now: float) -> int:
        self._purge_expired(now)
        return len(self._data)
