from __future__ import annotations

from aiohttp import web

from app.handlers import bad_request, check_api_key, read_input, unauthorized, validate_sid_format


async def handle_forget(request: web.Request) -> web.Response:
    cfg = request.app["config"]
    storage = request.app["storage"]

    if not check_api_key(request, cfg.api_key):
        return unauthorized()

    values, err = await read_input(request, cfg.forget_input, [cfg.sid_name])
    if err or values is None:
        return bad_request()

    if cfg.sid_name not in values:
        return bad_request()
    sid = values.get(cfg.sid_name, "")
    if sid == "" or len(sid) > cfg.sid_max_len or not validate_sid_format(sid):
        return bad_request()

    storage.delete(sid)
    return web.Response(status=204)
