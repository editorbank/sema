from aiohttp import web
async def handle(request):
    return web.json_response({"status": "ok"}, content_type="application/json")
