from __future__ import annotations

import secrets
import time

from aiohttp import web

from app.handlers import bad_request, check_api_key, read_input, set_cookie, unauthorized


def _valid_subject(subject: str, max_len: int) -> bool:
    if subject == "":
        return False
    if subject.strip() == "":
        return False
    if len(subject) > max_len:
        return False
    return True


async def handle_create(request: web.Request) -> web.Response:
    cfg = request.app["config"]
    storage = request.app["storage"]

    if not check_api_key(request, cfg.api_key):
        return unauthorized()

    values, err = await read_input(request, cfg.create_input, [cfg.subject_name, cfg.meta_name])
    if err or values is None:
        return bad_request()

    subject = values.get(cfg.subject_name)
    if subject is None or not _valid_subject(subject, cfg.subject_max_len):
        return bad_request()

    meta = values.get(cfg.meta_name, "")
    if not isinstance(meta, str):
        return bad_request()
    if len(meta) > cfg.meta_max_len:
        return bad_request()

    now = time.time()
    ttl = cfg.ttl_default
    # TTL_LIMIT check per config; runtime sanity (config already validates) - but keep safe
    if cfg.ttl_limit > 0:
        ttl = min(ttl, cfg.ttl_limit)
    expires_at = now + ttl
    expires_in = int(ttl)

    # generate sid, handle collision
    sid = None
    for _ in range(10):
        candidate = secrets.token_urlsafe(32)
        if len(candidate) > cfg.sid_max_len:
            # should not happen with default 64, but be safe
            candidate = candidate[: cfg.sid_max_len]
        if storage.get(candidate, now) is None:
            # ensure not colliding with active; also avoid recently expired still in dict cleaned by get
            sid = candidate
            break
    if sid is None:
        # extremely unlikely; try once more without check
        sid = secrets.token_urlsafe(32)[: cfg.sid_max_len]

    storage.put(sid, subject, meta, now, expires_at)

    if cfg.create_output == "body_json":
        return web.json_response({cfg.sid_name: sid, "expires_in": expires_in}, status=200)
    if cfg.create_output == "cookie":
        resp = web.Response(status=200)
        set_cookie(resp, cfg.sid_name, sid, expires_in, cfg.cookie_secure)
        return resp
    if cfg.create_output == "header":
        resp = web.Response(status=200)
        resp.headers[cfg.sid_name] = sid
        resp.headers["X-Remote-User"] = subject
        return resp

    return bad_request()
