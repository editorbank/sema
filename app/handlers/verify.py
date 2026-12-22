from __future__ import annotations

import time

from aiohttp import web

from app.handlers import bad_request, check_api_key, read_input, set_cookie, unauthorized, validate_sid_format, clear_cookie


async def handle_verify(request: web.Request) -> web.Response:
    cfg = request.app["config"]
    storage = request.app["storage"]

    if not check_api_key(request, cfg.api_key):
        return unauthorized()

    values, err = await read_input(request, cfg.verify_input, [cfg.sid_name])
    if err or values is None:
        return bad_request()

    sid_present = cfg.sid_name in values
    def _miss_401():
        resp = unauthorized()
        if cfg.verify_output in ("cookie_and_header", "cookie_and_body_json", "cookie"):
            clear_cookie(resp, cfg.sid_name, cfg.cookie_secure)
        request["session_miss"] = True
        return resp

    if not sid_present:
        # missing sid -> 401 (no storage access)
        return _miss_401()

    sid = values.get(cfg.sid_name, "")
    # empty value is considered passed -> 401 per TZ
    if sid == "":
        return _miss_401()
    if len(sid) > cfg.sid_max_len:
        return bad_request()
    if not validate_sid_format(sid):
        return _miss_401()

    now = time.time()
    sess = storage.get(sid, now)
    if sess is None:
        return _miss_401()

    # check absolute TTL limit
    if cfg.ttl_limit > 0 and now >= (sess.created_at + cfg.ttl_limit):
        storage.delete(sid)
        return _miss_401()

    # extend
    new_expires_at = now + cfg.ttl_default
    if cfg.ttl_limit > 0:
        cap = sess.created_at + cfg.ttl_limit
        if new_expires_at > cap:
            new_expires_at = cap
    # if cap already passed handled above; but could be equal now
    if new_expires_at <= now:
        storage.delete(sid)
        return _miss_401()

    storage.extend(sid, new_expires_at)
    remaining = int(max(0, new_expires_at - now))

    # build response
    if cfg.verify_output == "body_json":
        resp = web.json_response({cfg.subject_name: sess.subject, cfg.meta_name: sess.meta}, status=200)
    elif cfg.verify_output == "header":
        resp = web.Response(status=200)
    elif cfg.verify_output == "cookie_and_header":
        resp = web.Response(status=200)
        resp.headers["X-Session-Meta"] = sess.meta
        set_cookie(resp, cfg.sid_name, sid, remaining, cfg.cookie_secure)
    elif cfg.verify_output == "cookie_and_body_json":
        resp = web.json_response({cfg.subject_name: sess.subject, cfg.meta_name: sess.meta}, status=200)
        set_cookie(resp, cfg.sid_name, sid, remaining, cfg.cookie_secure)
    else:
        return bad_request()

    resp.headers["X-Remote-User"] = sess.subject
    request["session_hit"] = True
    return resp
