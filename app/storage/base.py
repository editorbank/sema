"""Интерфейс хранилища (раздел 3 ТЗ)."""
from __future__ import annotations

import abc
from typing import Any, Mapping


class Storage(abc.ABC):
    """Хранилище сессий. Все времена — монотонные секунды (time.monotonic)."""

    @abc.abstractmethod
    def put(self, sid: str, subject: str, meta: str, now: float, ttl: float) -> None:
        """Создание/перезапись со сбросом created_at; запись становится самой свежей."""

    @abc.abstractmethod
    def get(self, sid: str, now: float) -> Mapping[str, Any] | None:
        """Запись или None. Истёкшая запись удаляется и считается промахом.
        При успехе запись становится самой свежей (LRU)."""

    @abc.abstractmethod
    def extend(self, sid: str, expires_at: float) -> bool:
        """Новый expires_at без изменения created_at и позиции LRU."""

    @abc.abstractmethod
    def delete(self, sid: str) -> None:
        """Идемпотентное удаление."""

    @abc.abstractmethod
    def active_count(self, now: float) -> int:
        """Число неистёкших записей на момент now."""
