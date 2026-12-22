from __future__ import annotations

import logging
import time
from typing import Awaitable, Callable

from aiohttp import web

from app.config import ConfigError, load_config
from app.handlers import method_not_allowed, not_found
from app.handlers.create import handle_create
from app.handlers.forget import handle_forget
from app.handlers.health import handle_health
from app.handlers.metrics import handle_metrics
from app.handlers.verify import handle_verify
from app.metrics import Metrics
from app.storage.memory import MemoryStorage


def _kind_for_path(path: str, cfg) -> str:
    if cfg.create_path and path == cfg.create_path and cfg.create_method:
        return "create"
    if cfg.verify_path and path == cfg.verify_path and cfg.verify_method:
        return "verify"
    if cfg.forget_path and path == cfg.forget_path and cfg.forget_method:
        return "forget"
    if cfg.health_path and path == cfg.health_path:
        return "health"
    if cfg.metrics_path and path == cfg.metrics_path:
        return "metrics"
    return "other"


@web.middleware
async def error_middleware(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
    try:
        return await handler(request)
    except web.HTTPMethodNotAllowed:
        return method_not_allowed()
    except web.HTTPNotFound:
        return not_found()
    except web.HTTPException as ex:
        if ex.status == 404:
            return not_found()
        if ex.status == 405:
            return method_not_allowed()
        if ex.status >= 500:
            return web.json_response({"error": "internal"}, status=500)
        return web.json_response({"error": "bad_request"}, status=400)
    except Exception:
        logging.getLogger("sema").exception("internal error")
        return web.json_response({"error": "internal"}, status=500)


@web.middleware
async def metrics_middleware(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
    cfg = request.app["config"]
    metrics: Metrics = request.app["metrics"]
    kind = _kind_for_path(request.path, cfg)
    start = time.perf_counter()
    resp = await handler(request)
    dur = time.perf_counter() - start
    metrics.inc_request(str(resp.status), kind)
    metrics.observe(kind, dur)
    if kind == "verify":
        if request.get("session_hit"):
            metrics.inc_verify_hit()
        elif request.get("session_miss"):
            metrics.inc_verify_miss()
    if kind == "forget" and resp.status == 204:
        metrics.inc_forget()
    return resp


def create_app(config=None) -> web.Application:
    cfg = config or load_config()
    # metrics outermost, error inner (converts exceptions to responses)
    app = web.Application(middlewares=[metrics_middleware, error_middleware])
    app["config"] = cfg
    app["storage"] = MemoryStorage(cfg.memory_size)
    app["metrics"] = Metrics(enabled=bool(cfg.metrics_path))

    def add(path: str, method: str, handler):
        if not path or not method:
            return
        app.router.add_route(method, path, handler)

    add(cfg.create_path, cfg.create_method, handle_create)
    add(cfg.verify_path, cfg.verify_method, handle_verify)
    add(cfg.forget_path, cfg.forget_method, handle_forget)
    add(cfg.health_path, "GET", handle_health)
    add(cfg.metrics_path, "GET", handle_metrics)

    return app


def run() -> None:
    try:
        cfg = load_config()
    except ConfigError as e:
        print(f"ConfigError: {e}", flush=True)
        raise SystemExit(2)

    logging.basicConfig(level=getattr(logging, cfg.log_level), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    for w in cfg.warnings:
        logging.getLogger("sema").warning(w)

    app = create_app(cfg)
    web.run_app(app, host="0.0.0.0", port=cfg.port, access_log=None)


if __name__ == "__main__":
    run()
