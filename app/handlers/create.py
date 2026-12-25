"""Эндпоинт create (ТЗ 0.3)."""
from __future__ import annotations

import secrets

from aiohttp import web

from ..config import Config
from ..storage.base import Storage
from .common import (
    error_response,
    format_response,
    read_body_json,
    require_api_key,
    source_value,
)


def make_sid() -> str:
    return secrets.token_urlsafe(32)


async def handle(request: web.Request) -> web.Response:
    cfg: Config = request.app["config"]
    storage: Storage = request.app["storage"]
    clock = request.app["clock"]

    denied = require_api_key(request)
    if denied is not None:
        return denied

    source = cfg.input_kind["create"]
    body = None
    if source == "body_json":
        body = await read_body_json(request)
        if body is None:
            return error_response(400, "bad_request")

    subject = source_value(source, request, body, cfg.subject_name)
    if body is not None and cfg.meta_name in body and body[cfg.meta_name] is None:
        return error_response(400, "bad_request")
    meta = source_value(source, request, body, cfg.meta_name)

    if not isinstance(subject, str) or (meta is not None and not isinstance(meta, str)):
        return error_response(400, "bad_request")
    if not subject.strip():
        return error_response(400, "bad_request")
    if len(subject) > cfg.subject_max_len or (meta is not None and len(meta) > cfg.meta_max_len):
        return error_response(400, "bad_request")

    meta = meta or ""
    ttl = cfg.ttl_default
    now = clock()

    while True:
        sid = make_sid()
        if storage.get(sid, now) is None:
            break

    storage.put(sid, subject, meta, now, ttl)
    return format_response(
        cfg,
        cfg.output_kind["create"],
        sid=sid,
        ttl=ttl,
        subject=subject,
        meta=meta,
    )
