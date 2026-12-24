import time
from aiohttp import web
from app.metrics import render

async def handle(request):
    cfg = request.app["config"]; store = request.app["storage"]
    body = render(store, cfg)
    return web.Response(text=body, content_type="text/plain; version=0.0.4; charset=utf-8")
