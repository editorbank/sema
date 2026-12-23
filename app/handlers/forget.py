"""Эндпоинт forget: мгновенный отзыв, идемпотентный."""
from __future__ import annotations

import re

from aiohttp import web

from ..handlers.common import error_response, read_body_json, require_api_key, source_value

SID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


async def handle(request: web.Request) -> web.Response:
    err = require_api_key(request)
    if err is not None:
        return err

    cfg = request.app["cfg"]
    source = cfg.input_kind["forget"]

    body = None
    if source == "body_json":
        try:
            body = await read_body_json(request)
        except web.HTTPBadRequest:
            return error_response(400, "bad_request")

    sid = source_value(source, request, body, cfg.sid_name)
    if not isinstance(sid, str) or sid == "":
        return error_response(400, "bad_request")
    if len(sid) > cfg.sid_max_len or not SID_RE.match(sid):
        return error_response(400, "bad_request")

    request.app["storage"].delete(sid)
    request.app["metrics"].inc_forget()
    return web.Response(status=204)
