"""Служебный эндпоинт метрик Prometheus."""
from __future__ import annotations

from aiohttp import web

from ..storage.base import Storage


async def handle(request: web.Request) -> web.Response:
    storage: Storage = request.app["storage"]
    active = storage.active_count(request.app["clock"]())
    text = request.app["metrics"].render(active)
    return web.Response(
        text=text,
        content_type="text/plain",
        charset="utf-8",
        headers={"Prometheus-Text": "0.0.4"},
    )
