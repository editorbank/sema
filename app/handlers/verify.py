"""Эндпоинт verify (ТЗ 0.3)."""
from __future__ import annotations

import math

from aiohttp import web

from ..config import Config
from ..metrics import Metrics
from ..storage.base import Storage
from .common import (
    SID_RE,
    error_response,
    format_response,
    read_body_json,
    require_api_key,
    set_sid_cookie,
    source_value,
)


def _unauthorized(request: web.Request, metrics: Metrics, reset_cookie: bool) -> web.Response:
    metrics.inc_miss()
    resp = error_response(401, "unauthorized")
    cfg: Config = request.app["config"]
    if reset_cookie and cfg.output_kind["verify"].startswith("cookie"):
        set_sid_cookie(resp, cfg, "", 0)
    return resp


async def handle(request: web.Request) -> web.Response:
    cfg: Config = request.app["config"]
    storage: Storage = request.app["storage"]
    metrics: Metrics = request.app["metrics"]
    clock = request.app["clock"]

    denied = require_api_key(request)
    if denied is not None:
        return denied

    source = cfg.input_kind["verify"]
    body = None
    if source == "body_json":
        body = await read_body_json(request)
        if body is None:
            return error_response(400, "bad_request")
        if cfg.sid_name in body and body[cfg.sid_name] is None:
            return error_response(400, "bad_request")

    sid = source_value(source, request, body, cfg.sid_name)
    if sid is None or sid == "":
        return _unauthorized(request, metrics, True)
    if not isinstance(sid, str) or len(sid) > cfg.sid_max_len or not SID_RE.match(sid):
        return error_response(400, "bad_request")

    now = clock()
    rec = storage.get(sid, now)
    if rec is None:
        return _unauthorized(request, metrics, True)

    created_at = rec["created_at"]
    cap = created_at + cfg.ttl_limit if cfg.ttl_limit > 0 else None
    if cap is not None and now >= cap:
        storage.delete(sid)
        return _unauthorized(request, metrics, True)

    new_expires = now + cfg.ttl_default
    if cap is not None:
        new_expires = min(new_expires, cap)
    storage.extend(sid, new_expires)

    remaining = cfg.ttl_default
    if cap is not None:
        left = cap - now
        remaining = min(remaining, math.floor(left + 4 * math.ulp(left)))
    remaining = max(1, remaining)
    metrics.inc_hit()
    return format_response(
        cfg,
        cfg.output_kind["verify"],
        sid=sid,
        ttl=remaining,
        subject=rec["subject"],
        meta=rec["meta"],
    )
