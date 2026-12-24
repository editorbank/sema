"""Эндпоинт verify."""
from __future__ import annotations

import re
import time

from aiohttp import web

from ..handlers.common import error_response, read_body_json, require_api_key, source_value

SID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _cookie_expiry(resp: web.Response, name: str, value: str, max_age: int | None, secure: bool) -> None:
    resp.set_cookie(
        name,
        value,
        max_age=max_age,
        path="/",
        httponly=True,
        samesite="Lax",
        secure=secure,
    )


async def handle(request: web.Request) -> web.Response:
    err = require_api_key(request)
    if err is not None:
        return err

    cfg = request.app["cfg"]
    storage = request.app["storage"]
    source = cfg.input_kind["verify"]

    body = None
    if source == "body_json":
        try:
            body = await read_body_json(request)
        except web.HTTPBadRequest:
            return error_response(400, "bad_request")

    sid = source_value(source, request, body, cfg.sid_name)
    if not isinstance(sid, str) or sid == "":
        # отсутствие или пустое значение sid — промах без обращения к хранилищу
        request.app["metrics"].inc_miss()
        return _deny(request, "unauthorized")

    if len(sid) > cfg.sid_max_len or not SID_RE.match(sid):
        return error_response(400, "bad_request")

    now = request.app["clock"]()
    rec = storage.get(sid, now)
    if rec is None:
        request.app["metrics"].inc_miss()
        return _deny(request, "unauthorized")

    created_at = rec["created_at"]
    if cfg.ttl_limit > 0 and now >= created_at + cfg.ttl_limit:
        storage.delete(sid)
        request.app["metrics"].inc_miss()
        return _deny(request, "unauthorized")

    new_expires = now + cfg.ttl_default
    if cfg.ttl_limit > 0:
        new_expires = min(new_expires, created_at + cfg.ttl_limit)
    storage.extend(sid, new_expires)
    remaining = max(1, int(new_expires - now))

    request.app["metrics"].inc_hit()
    output = cfg.output_kind["verify"]
    resp = web.Response(status=200)
    resp.headers["X-Remote-User"] = rec["subject"]

    if output == "body_json":
        resp = web.json_response({cfg.subject_name: rec["subject"], cfg.meta_name: rec["meta"]}, status=200)
        resp.headers["X-Remote-User"] = rec["subject"]
    elif output == "cookie_and_header":
        _cookie_expiry(resp, cfg.sid_name, sid, remaining, cfg.cookie_secure)
        resp.headers["X-Session-Meta"] = rec["meta"]
    elif output == "cookie_and_body_json":
        resp = web.json_response({cfg.subject_name: rec["subject"], cfg.meta_name: rec["meta"]}, status=200)
        resp.headers["X-Remote-User"] = rec["subject"]
        _cookie_expiry(resp, cfg.sid_name, sid, remaining, cfg.cookie_secure)
    # header — только X-Remote-User; meta недоступна (см. ТЗ)
    return resp


def _deny(request: web.Request, code: str) -> web.Response:
    cfg = request.app["cfg"]
    resp = error_response(401, code)
    if cfg.output_kind["verify"].startswith("cookie"):
        # удаляем куку у клиента, чтобы он не таскал мёртвый sid
        _cookie_expiry(resp, cfg.sid_name, "", 0, cfg.cookie_secure)
    return resp
