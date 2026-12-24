import json, secrets, time
from aiohttp import web
from app.metrics import inc, observe

async def _read_params(request, cfg):
    src = cfg.create_input
    sub = cfg.subject_name; meta = cfg.meta_name
    if src == "cookie":
        return request.cookies.get(sub, ""), request.cookies.get(meta, "")
    if src == "header":
        return request.headers.get(sub, ""), request.headers.get(meta, "")
    if src == "query_string":
        return request.query.get(sub, ""), request.query.get(meta, "")
    if src == "body_json":
        try:
            body = json.loads(await request.text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, None
        if not isinstance(body, dict):
            return None, None
        return body.get(sub, ""), body.get(meta, "")
    return None, None

async def handle(request):
    cfg = request.app["config"]; store = request.app["storage"]
    t0 = time.monotonic()
    if request.headers.get("X-Api-Key", "") != cfg.api_key:
        inc("sema_requests_total", {"code": "401", "kind": "create"})
        return web.json_response({"error": "unauthorized"}, status=401)

    subject, meta = await _read_params(request, cfg)
    if subject is None:
        return web.json_response({"error": "bad_request"}, status=400)

    if not subject or subject.strip() == "" or len(subject) > cfg.subject_max_len:
        return web.json_response({"error": "bad_request"}, status=400)
    if meta and len(meta) > cfg.meta_max_len:
        return web.json_response({"error": "bad_request"}, status=400)

    sid = secrets.token_urlsafe(32)
    while store.get(sid) is not None:
        sid = secrets.token_urlsafe(32)

    now = time.monotonic()
    store.put(sid, subject, meta, now, cfg.ttl_default)
    remaining = cfg.ttl_default

    out = cfg.create_output
    resp = web.Response(status=200)
    if out == "body_json":
        resp.body = json.dumps({cfg.sid_name: sid, "expires_in": remaining}).encode()
        resp.content_type = "application/json"
    elif out == "header":
        resp.headers[cfg.sid_name] = sid
    elif out == "cookie":
        _set_cookie(resp, cfg, sid, remaining)
    elif out == "cookie_and_header":
        _set_cookie(resp, cfg, sid, remaining)
        resp.headers["expires_in"] = str(remaining)

    inc("sema_requests_total", {"code": "200", "kind": "create"})
    observe("sema_request_seconds", {"kind": "create"}, time.monotonic() - t0)
    return resp

def _set_cookie(resp, cfg, sid, max_age):
    flags = "HttpOnly; SameSite=Lax; Path=/"
    if cfg.cookie_secure: flags += "; Secure"
    resp.headers["Set-Cookie"] = f"{cfg.sid_name}={sid}; Max-Age={max_age}; {flags}"
