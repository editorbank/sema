import json, time
from aiohttp import web
from app.metrics import inc, observe

def _read_sid(request, cfg):
    src = cfg.forget_input; name = cfg.sid_name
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
        inc("sema_requests_total", {"code": "401", "kind": "forget"})
        return web.json_response({"error": "unauthorized"}, status=401)
    sid, err = _read_sid(request, cfg)
    if err:
        return web.json_response({"error": "bad_request"}, status=400)
    if not sid or len(sid) > cfg.sid_max_len or not _valid(sid):
        return web.json_response({"error": "bad_request"}, status=400)
    store.delete(sid)
    inc("sema_forget_total", {})
    inc("sema_requests_total", {"code": "204", "kind": "forget"})
    observe("sema_request_seconds", {"kind": "forget"}, time.monotonic() - t0)
    return web.Response(status=204)

def _valid(sid):
    import re
    return bool(re.fullmatch(r"^[A-Za-z0-9_-]+$", sid))
