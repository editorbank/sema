import heapq, time, threading
from typing import Optional, Tuple
from .base import Storage

class _Entry:
    __slots__ = ("subject", "meta", "created_at", "expires_at", "key")
    def __init__(self, subject, meta, created_at, expires_at, key):
        self.subject = subject; self.meta = meta
        self.created_at = created_at; self.expires_at = expires_at; self.key = key

class _Node:
    __slots__ = ("key", "prev", "next")
    def __init__(self, key):
        self.key = key; self.prev = self.next = None

class MemoryStorage(Storage):
    def __init__(self, max_size: int):
        self._max = max_size
        self._data = {}
        self._head = _Node(None); self._tail = _Node(None)
        self._head.next = self._tail; self._tail.prev = self._head
        self._heap = []
        self._lock = threading.Lock()

    def _remove(self, node):
        node.prev.next = node.next; node.next.prev = node.prev
    def _push_front(self, node):
        node.next = self._head.next; node.prev = self._head
        self._head.next.prev = node; self._head.next = node
    def _touch(self, entry):
        self._remove(entry.key); self._push_front(entry.key)
    def _evict_lru(self):
        node = self._tail.prev
        if node is self._head: return
        self._remove(node); self._data.pop(node.key, None)

    def _purge_expired(self):
        now = time.monotonic()
        while self._heap and self._heap[0][0] <= now:
            exp, sid = heapq.heappop(self._heap)
            e = self._data.get(sid)
            if e is None or e.expires_at != exp:
                continue
            self._remove(e.key); del self._data[sid]

    def put(self, sid, subject, meta, created_at, ttl):
        with self._lock:
            self._purge_expired()
            if sid in self._data:
                self._remove(self._data[sid].key)
            if len(self._data) >= self._max:
                self._evict_lru()
            node = _Node(sid); self._push_front(node)
            expires = created_at + ttl
            self._data[sid] = _Entry(subject, meta, created_at, expires, node)
            heapq.heappush(self._heap, (expires, sid))

    def get(self, sid):
        with self._lock:
            e = self._data.get(sid)
            if e is None: return None
            if e.expires_at <= time.monotonic():
                self._remove(e.key); del self._data[sid]; return None
            self._touch(e)
            return (e.subject, e.meta, e.created_at, e.expires_at)

    def extend(self, sid, expires_at):
        with self._lock:
            e = self._data.get(sid)
            if e is None or e.expires_at <= time.monotonic():
                if e is not None:
                    self._remove(e.key); del self._data[sid]
                return False
            e.expires_at = expires_at
            heapq.heappush(self._heap, (expires_at, sid))
            return True

    def delete(self, sid):
        with self._lock:
            e = self._data.pop(sid, None)
            if e is not None: self._remove(e.key)
