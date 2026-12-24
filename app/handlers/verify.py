import re, json, time
from aiohttp import web
from app.metrics import inc, observe

SID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

def _read_sid(request, cfg):
    src = cfg.verify_input; name = cfg.sid_name
    if src == "cookie":
        return request.cookies.get(name, ""), 0
    if src == "header":
        return request.headers.get(name, ""), 0
    if src == "query_string":
        return request.query.get(name, ""), 0
    if src == "body_json":
        try:
            body = json.loads(request.body.decode("utf-8")) if request.body else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            return "", 400
        if not isinstance(body, dict):
            return "", 400
        return body.get(name, ""), 0
    return "", 400

async def handle(request):
    cfg = request.app["config"]; store = request.app["storage"]
    t0 = time.monotonic()
    if request.headers.get("X-Api-Key", "") != cfg.api_key:
        inc("sema_requests_total", {"code": "401", "kind": "verify"})
        return web.json_response({"error": "unauthorized"}, status=401)

    sid, err = _read_sid(request, cfg)
    if err:
        return web.json_response({"error": "bad_request"}, status=400)
    if not sid:
        inc("sema_verify_misses_total", {})
        inc("sema_requests_total", {"code": "401", "kind": "verify"})
        return web.json_response({"error": "unauthorized"}, status=401)
    if len(sid) > cfg.sid_max_len or not SID_RE.match(sid):
        inc("sema_requests_total", {"code": "400", "kind": "verify"})
        return web.json_response({"error": "bad_request"}, status=400)

    rec = store.get(sid)
    if rec is None:
        inc("sema_verify_misses_total", {})
        inc("sema_requests_total", {"code": "401", "kind": "verify"})
        return web.json_response({"error": "unauthorized"}, status=401)

    subject, meta, created_at, expires_at = rec
    now = time.monotonic()
    if cfg.ttl_limit > 0:
        ceiling = created_at + cfg.ttl_limit
        if now >= ceiling:
            store.delete(sid)
            inc("sema_verify_misses_total", {})
            inc("sema_requests_total", {"code": "401", "kind": "verify"})
            return web.json_response({"error": "unauthorized"}, status=401)
        new_exp = min(now + cfg.ttl_default, ceiling)
    else:
        new_exp = now + cfg.ttl_default
    store.extend(sid, new_exp)
    remaining = int(new_exp - now)

    out = cfg.verify_output
    resp = web.Response(status=200)
    resp.headers["X-Remote-User"] = subject
    if out == "body_json":
        resp.body = json.dumps({cfg.subject_name: subject, cfg.meta_name: meta}).encode()
        resp.content_type = "application/json"
    elif out == "cookie_and_header":
        _set_cookie(resp, cfg, sid, remaining)
        resp.headers["X-Session-Meta"] = meta
    elif out == "cookie_and_body_json":
        _set_cookie(resp, cfg, sid, remaining)
        resp.body = json.dumps({cfg.sid_name: sid, cfg.subject_name: subject, cfg.meta_name: meta}).encode()
        resp.content_type = "application/json"

    inc("sema_verify_hits_total", {})
    inc("sema_requests_total", {"code": "200", "kind": "verify"})
    observe("sema_request_seconds", {"kind": "verify"}, time.monotonic() - t0)
    return resp

def _set_cookie(resp, cfg, sid, max_age):
    flags = "HttpOnly; SameSite=Lax; Path=/"
    if cfg.cookie_secure: flags += "; Secure"
    resp.headers["Set-Cookie"] = f"{cfg.sid_name}={sid}; Max-Age={max_age}; {flags}"
