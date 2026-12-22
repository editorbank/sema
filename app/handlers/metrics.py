from __future__ import annotations

import time

from aiohttp import web


async def handle_metrics(request: web.Request) -> web.Response:
    metrics = request.app["metrics"]
    storage = request.app["storage"]
    now = time.time()
    text = metrics.render(storage.active_count(now))
    return web.Response(text=text, content_type="text/plain", charset="utf-8")
