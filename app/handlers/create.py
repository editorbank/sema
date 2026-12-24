"""Эндпоинт create."""
from __future__ import annotations

import secrets

from aiohttp import web

from ..handlers.common import error_response, read_body_json, require_api_key, source_value


async def handle(request: web.Request) -> web.Response:
    err = require_api_key(request)
    if err is not None:
        return err

    cfg = request.app["cfg"]
    storage = request.app["storage"]
    source = cfg.input_kind["create"]

    body = None
    if source == "body_json":
        try:
            body = await read_body_json(request)
        except web.HTTPBadRequest:
            return error_response(400, "bad_request")

    subject_raw = source_value(source, request, body, cfg.subject_name)
    meta_raw = source_value(source, request, body, cfg.meta_name)

    if body is not None and cfg.meta_name in body and body[cfg.meta_name] is None:
        return error_response(400, "bad_request")
    if not isinstance(subject_raw, str) or (meta_raw is not None and not isinstance(meta_raw, str)):
        return error_response(400, "bad_request")

    subject = subject_raw
    meta = "" if meta_raw is None else meta_raw

    if subject.strip() == "":
        return error_response(400, "bad_request")
    if len(subject) > cfg.subject_max_len or len(meta) > cfg.meta_max_len:
        return error_response(400, "bad_request")

    ttl = cfg.ttl_default
    if cfg.ttl_limit > 0:
        ttl = min(ttl, cfg.ttl_limit)

    now = request.app["clock"]()
    sid = secrets.token_urlsafe(32)
    while storage.get(sid, now) is not None:  # коллизия — генерируем заново
        sid = secrets.token_urlsafe(32)
    storage.put(sid, subject, meta, now, ttl)

    output = cfg.output_kind["create"]
    resp: web.Response
    if output == "body_json":
        resp = web.json_response({cfg.sid_name: sid, "expires_in": ttl}, status=200)
    elif output == "header":
        resp = web.Response(status=200)
        resp.headers[cfg.sid_name] = sid
    else:  # cookie
        resp = web.Response(status=200)
        resp.set_cookie(
            cfg.sid_name,
            sid,
            max_age=ttl,
            path="/",
            httponly=True,
            samesite="Lax",
            secure=cfg.cookie_secure,
        )
    return resp
