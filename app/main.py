"""Сборка приложения, маршруты, точка входа run()."""
from __future__ import annotations

import logging
import sys
import time

from aiohttp import web

from . import metrics as metrics_mod
from .config import Config, ConfigError, load_config
from .handlers import create, forget, health, verify
from .handlers import metrics as metrics_view
from .storage.memory import MemoryStorage

HANDLERS = {"create": create.handle, "verify": verify.handle, "forget": forget.handle}
LATENCY_KINDS = {"create", "verify", "forget", "health"}


@web.middleware
async def envelope(request: web.Request, handler):
    """Подсчёт метрик, латентность и единые JSON-тела ошибок."""
    started = time.monotonic()
    kind = request.app["kind_by_route"].get((request.method, request.path), "other")
    try:
        resp = await handler(request)
    except web.HTTPNotFound:
        resp = _error(404, "not_found")
    except web.HTTPMethodNotAllowed:
        resp = _error(405, "method_not_allowed")
    except web.HTTPBadRequest:
        resp = _error(400, "bad_request")
    except web.HTTPException:
        raise
    except Exception:
        logging.getLogger("sema").exception("internal error on %s", request.path)
        resp = _error(500, "internal")
    finally:
        code = resp.status
        request.app["metrics"].inc_request(code, kind)
        if kind in LATENCY_KINDS:
            request.app["metrics"].add_latency(kind, time.monotonic() - started)
    return resp


def _error(status: int, code: str) -> web.Response:
    return web.json_response({"error": code}, status=status)


def make_app(cfg: Config) -> web.Application:
    app = web.Application(middlewares=[envelope])
    app["config"] = cfg
    app["storage"] = MemoryStorage(cfg.memory_size)
    app["metrics"] = metrics_mod.Metrics(enabled=cfg.path["metrics"] is not None)
    app["clock"] = time.monotonic

    kind_by_route: dict[tuple[str, str], str] = {}
    app["kind_by_route"] = kind_by_route
    for kind in ("create", "verify", "forget"):
        path, method = cfg.path[kind], cfg.method[kind]
        if path is None or method is None:
            continue
        app.router.add_route(method, path, HANDLERS[kind])
        kind_by_route[(method, path)] = kind
    if cfg.path["health"]:
        app.router.add_get(cfg.path["health"], health.handle)
        kind_by_route[("GET", cfg.path["health"])] = "health"
    if cfg.path["metrics"]:
        app.router.add_get(cfg.path["metrics"], metrics_view.handle)
        kind_by_route[("GET", cfg.path["metrics"])] = "metrics"
    return app


def run() -> None:
    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        raise SystemExit(2)

    logging.basicConfig(level=cfg.log_level)
    log = logging.getLogger("sema")
    for w in cfg.warnings:
        log.warning("%s", w)

    app = make_app(cfg)
    web.run_app(app, host="0.0.0.0", port=cfg.port, access_log=None, handle_signals=True)


if __name__ == "__main__":
    run()
