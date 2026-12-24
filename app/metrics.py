import time, threading
from collections import defaultdict

_counters = defaultdict(float)
_sums = defaultdict(float)
_lock = threading.Lock()

def inc(name, labels):
    key = name + "{" + ",".join(f'{k}=\\"{v}\\"' for k,v in sorted(labels.items())) + "}"
    with _lock: _counters[key] += 1

def observe(name, labels, value):
    key = name + "{" + ",".join(f'{k}=\\"{v}\\"' for k,v in sorted(labels.items())) + "}"
    with _lock:
        _counters[key + "_count"] += 1
        _sums[key + "_sum"] += value

def render(store, cfg):
    lines = []
    for k, v in sorted(_counters.items()):
        lines.append(f"{k} {int(v)}")
    for k, v in sorted(_sums.items()):
        lines.append(f"{k} {v:.6f}")
    with _lock:
        active = sum(1 for e in store._data.values() if e.expires_at > time.monotonic())
    lines.append(f"sema_sessions_active {active}")
    return "\\n".join(lines) + "\\n"
