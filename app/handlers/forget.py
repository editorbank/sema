"""Эндпоинт forget (ТЗ 0.3)."""
from __future__ import annotations

from aiohttp import web

from ..config import Config
from ..metrics import Metrics
from ..storage.base import Storage
from .common import (
    SID_RE,
    error_response,
    read_body_json,
    require_api_key,
    set_sid_cookie,
    source_value,
)


async def handle(request: web.Request) -> web.Response:
    cfg: Config = request.app["config"]
    storage: Storage = request.app["storage"]
    metrics: Metrics = request.app["metrics"]

    denied = require_api_key(request)
    if denied is not None:
        return denied

    source = cfg.input_kind["forget"]
    body = None
    if source == "body_json":
        body = await read_body_json(request)
        if body is None:
            return error_response(400, "bad_request")
        if cfg.sid_name in body and body[cfg.sid_name] is None:
            return error_response(400, "bad_request")

    sid = source_value(source, request, body, cfg.sid_name)
    if sid is None or sid == "":
        metrics.inc_forget()
        resp = web.Response(status=204)
        if cfg.output_kind["forget"] == "cookie":
            set_sid_cookie(resp, cfg, "", 0)
        return resp

    if not isinstance(sid, str) or len(sid) > cfg.sid_max_len or not SID_RE.match(sid):
        return error_response(400, "bad_request")

    storage.delete(sid)
    metrics.inc_forget()
    resp = web.Response(status=204)
    if cfg.output_kind["forget"] == "cookie":
        set_sid_cookie(resp, cfg, "", 0)
    return resp
