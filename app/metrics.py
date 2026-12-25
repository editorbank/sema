"""Счётчики и рендер Prometheus (раздел 6 ТЗ), без prometheus_client."""
from __future__ import annotations

CODES = (200, 204, 400, 401, 404, 405, 500)
KINDS = ("create", "verify", "forget", "health", "metrics", "other")
LATENCY_KINDS = ("create", "verify", "forget", "health")


def _esc(label: str) -> str:
    return label.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


class Metrics:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._requests: dict[tuple[int, str], int] = {}
        self._hits = 0
        self._misses = 0
        self._forgets = 0
        self._latency: dict[str, list[float]] = {}

    def inc_request(self, code: int, kind: str) -> None:
        if not self.enabled:
            return
        key = (code, kind)
        self._requests[key] = self._requests.get(key, 0) + 1

    def inc_hit(self) -> None:
        if self.enabled:
            self._hits += 1

    def inc_miss(self) -> None:
        if self.enabled:
            self._misses += 1

    def inc_forget(self) -> None:
        if self.enabled:
            self._forgets += 1

    def add_latency(self, kind: str, seconds: float) -> None:
        if not self.enabled or kind not in LATENCY_KINDS:
            return
        bucket = self._latency.setdefault(kind, [0, 0.0])
        bucket[0] += 1
        bucket[1] += seconds

    def render(self, active: int) -> str:
        out: list[str] = []
        out.append("# HELP sema_requests_total Requests by HTTP code and endpoint kind.")
        out.append("# TYPE sema_requests_total counter")
        for kind in KINDS:
            for code in CODES:
                n = self._requests.get((code, kind), 0)
                out.append(
                    f'sema_requests_total{{code="{code}",kind="{_esc(kind)}"}} {n}'
                )
        out.append("# HELP sema_verify_hits_total Successful verify responses.")
        out.append("# TYPE sema_verify_hits_total counter")
        out.append(f"sema_verify_hits_total {self._hits}")
        out.append("# HELP sema_verify_misses_total verify 401 caused by the session, not the API key.")
        out.append("# TYPE sema_verify_misses_total counter")
        out.append(f"sema_verify_misses_total {self._misses}")
        out.append("# HELP sema_forget_total forget responses with 204, including unknown sessions.")
        out.append("# TYPE sema_forget_total counter")
        out.append(f"sema_forget_total {self._forgets}")
        out.append("# HELP sema_sessions_active Non-expired sessions at scrape time.")
        out.append("# TYPE sema_sessions_active gauge")
        out.append(f"sema_sessions_active {active}")
        out.append("# HELP sema_request_seconds Request latency by endpoint kind.")
        out.append("# TYPE sema_request_seconds summary")
        for kind in LATENCY_KINDS:
            count, total = self._latency.get(kind, [0, 0.0])
            out.append(f'sema_request_seconds_count{{kind="{_esc(kind)}"}} {count}')
            out.append(f'sema_request_seconds_sum{{kind="{_esc(kind)}"}} {total:.6f}')
        out.append("")  # завершающий перевод строки
        NL = chr(10)
        return NL.join(out) + NL
