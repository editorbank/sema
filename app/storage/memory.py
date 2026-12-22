from __future__ import annotations

import heapq
from collections import OrderedDict
from typing import Optional

from app.storage.base import Session


class MemoryStorage:
    def __init__(self, max_size: int) -> None:
        if max_size <= 0:
            raise ValueError("max_size must be > 0")
        self._max_size = max_size
        self._data: OrderedDict[str, Session] = OrderedDict()
        self._expiry_heap: list[tuple[float, str]] = []

    def _is_expired(self, sess: Session, now: float) -> bool:
        return sess.expires_at <= now

    def _pop_expired(self, now: float) -> None:
        # Lazy min-heap cleanup: remove expired/stale entries.
        while self._expiry_heap:
            exp, sid = self._expiry_heap[0]
            if exp > now:
                break
            heapq.heappop(self._expiry_heap)
            cur = self._data.get(sid)
            if cur is None:
                continue
            # stale heap entry (session replaced/extended/deleted with different expiry)
            if cur.expires_at != exp:
                continue
            # expired
            if cur.expires_at <= now:
                del self._data[sid]

    def put(self, sid: str, subject: str, meta: str, created_at: float, expires_at: float) -> None:
        now = created_at
        self._pop_expired(now)
        if sid in self._data:
            del self._data[sid]
        # evict LRU while over capacity (after inserting we must be <= max)
        # make room for new one
        while len(self._data) >= self._max_size:
            self._data.popitem(last=False)
        sess = Session(subject=subject, meta=meta, created_at=created_at, expires_at=expires_at)
        self._data[sid] = sess  # newest at end
        heapq.heappush(self._expiry_heap, (expires_at, sid))

    def get(self, sid: str, now: float) -> Optional[Session]:
        sess = self._data.get(sid)
        if sess is None:
            return None
        if self._is_expired(sess, now):
            # delete expired on access
            del self._data[sid]
            return None
        # mark as recently used
        self._data.move_to_end(sid, last=True)
        return sess

    def extend(self, sid: str, expires_at: float) -> bool:
        sess = self._data.get(sid)
        if sess is None:
            return False
        sess.expires_at = expires_at
        # do NOT move LRU position; push new heap entry (old becomes stale)
        heapq.heappush(self._expiry_heap, (expires_at, sid))
        return True

    def delete(self, sid: str) -> None:
        self._data.pop(sid, None)
        # heap entry becomes stale; cleaned lazily

    def active_count(self, now: float) -> int:
        # linear pass allowed on /metrics
        expired = [sid for sid, s in self._data.items() if s.expires_at <= now]
        for sid in expired:
            # only delete if still same expired object
            cur = self._data.get(sid)
            if cur is not None and cur.expires_at <= now:
                del self._data[sid]
        return len(self._data)
