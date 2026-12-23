"""Служебный health-check."""
from __future__ import annotations

from aiohttp import web


async def handle(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})
