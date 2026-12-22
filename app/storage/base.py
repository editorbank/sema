from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol


@dataclass
class Session:
    subject: str
    meta: str
    created_at: float
    expires_at: float


class Storage(Protocol):
    def put(self, sid: str, subject: str, meta: str, created_at: float, expires_at: float) -> None:
        ...

    def get(self, sid: str, now: float) -> Optional[Session]:
        ...

    def extend(self, sid: str, expires_at: float) -> bool:
        ...

    def delete(self, sid: str) -> None:
        ...

    def active_count(self, now: float) -> int:
        ...
