from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Tuple

ALLOWED_CODES = {"200", "204", "400", "401", "404", "405", "500"}
KINDS = {"create", "verify", "forget", "health", "metrics", "other"}
SUMMARY_KINDS = {"create", "verify", "forget", "health"}


@dataclass
class Metrics:
    enabled: bool = True
    requests_total: Dict[Tuple[str, str], int] = field(default_factory=dict)
    verify_hits: int = 0
    verify_misses: int = 0
    forget_total: int = 0
    summary_count: Dict[str, int] = field(default_factory=dict)
    summary_sum: Dict[str, float] = field(default_factory=dict)

    def inc_request(self, code: str, kind: str) -> None:
        if not self.enabled:
            return
        if kind not in KINDS:
            kind = "other"
        key = (code, kind)
        self.requests_total[key] = self.requests_total.get(key, 0) + 1

    def inc_verify_hit(self) -> None:
        if not self.enabled:
            return
        self.verify_hits += 1

    def inc_verify_miss(self) -> None:
        if not self.enabled:
            return
        self.verify_misses += 1

    def inc_forget(self) -> None:
        if not self.enabled:
            return
        self.forget_total += 1

    def observe(self, kind: str, seconds: float) -> None:
        if not self.enabled:
            return
        if kind not in SUMMARY_KINDS:
            return
        self.summary_count[kind] = self.summary_count.get(kind, 0) + 1
        self.summary_sum[kind] = self.summary_sum.get(kind, 0.0) + seconds

    def render(self, sessions_active: int) -> str:
        lines: list[str] = []
        lines.append("# HELP sema_requests_total Total requests")
        lines.append("# TYPE sema_requests_total counter")
        # emit in stable order for tests
        for kind in ["create", "verify", "forget", "health", "metrics", "other"]:
            for code in ["200", "204", "400", "401", "404", "405", "500"]:
                v = self.requests_total.get((code, kind), 0)
                if v:
                    lines.append(f'sema_requests_total{{code="{code}",kind="{kind}"}} {v}')
        # also ensure at least no crash; prometheus allows missing zeros

        lines.append("# HELP sema_verify_hits_total Successful verify responses")
        lines.append("# TYPE sema_verify_hits_total counter")
        lines.append(f"sema_verify_hits_total {self.verify_hits}")
        lines.append("# HELP sema_verify_misses_total Verify misses due to session")
        lines.append("# TYPE sema_verify_misses_total counter")
        lines.append(f"sema_verify_misses_total {self.verify_misses}")
        lines.append("# HELP sema_forget_total Forget requests")
        lines.append("# TYPE sema_forget_total counter")
        lines.append(f"sema_forget_total {self.forget_total}")
        lines.append("# HELP sema_sessions_active Active non-expired sessions")
        lines.append("# TYPE sema_sessions_active gauge")
        lines.append(f"sema_sessions_active {sessions_active}")

        lines.append("# HELP sema_request_seconds Request duration in seconds")
        lines.append("# TYPE sema_request_seconds summary")
        for kind in ["create", "verify", "forget", "health"]:
            c = self.summary_count.get(kind, 0)
            s = self.summary_sum.get(kind, 0.0)
            if c:
                lines.append(f'sema_request_seconds_count{{kind="{kind}"}} {c}')
                lines.append(f'sema_request_seconds_sum{{kind="{kind}"}} {s}')
        return "\n".join(lines) + "\n"
