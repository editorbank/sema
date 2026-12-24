import asyncio, logging, signal
from aiohttp import web
from app.config import load_config
from app.storage.memory import MemoryStorage
from app.handlers import create, verify, forget, health, metrics as metrics_handler

log = logging.getLogger("sema")

def _json_error_middleware(app):
    """ФАБРИКА middleware. aiohttp вызывает каждый элемент middlewares=[...] как
    m(app, handler) и ожидает корутину middleware(request). Передача внутренней
    корутины напрямую ломала сигнатуру -> TypeError 'takes 1 positional argument
    but 2 were given' -> 500 на КАЖДОМ запросе, включая /health."""
    @web.middleware
    async def middleware(request, handler):
        try:
            return await handler(request)
        except web.HTTPException as ex:
            mapping = {400: "bad_request", 401: "unauthorized",
                       404: "not_found", 405: "method_not_allowed",
                       500: "internal"}
            if ex.status in mapping:
                return web.json_response({"error": mapping[ex.status]}, status=ex.status,
                                         content_type="application/json")
            raise
    return middleware

def _route(app, path, method, handler):
    if not path:
        return
    app.router.add_route(method, path, handler)

def build_app(cfg):
    """Единственная точка сборки. app["storage"] кладётся ДО start —
    и для run(), и для тестов; забыть storage в фикстуре невозможно структурно."""
    app = web.Application(middlewares=[_json_error_middleware], logger=log)   # ФАБРИКА, не вызов
    app["config"] = cfg
    app["storage"] = MemoryStorage(cfg.memory_size)
    _route(app, cfg.create_path, cfg.create_method, create.handle)
    _route(app, cfg.verify_path, cfg.verify_method, verify.handle)
    _route(app, cfg.forget_path, cfg.forget_method, forget.handle)
    if cfg.health_path:
        app.router.add_get(cfg.health_path, health.handle)
    if cfg.metrics_path:
        app.router.add_get(cfg.metrics_path, metrics_handler.handle)
    return app

def run():
    cfg = load_config()
    logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    app = build_app(cfg)

    runner = web.AppRunner(app, access_log=None)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(runner.setup())
        site = web.TCPSite(runner, "0.0.0.0", cfg.port, reuse_port=True)
        loop.run_until_complete(site.start())

        stop = loop.create_future()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, stop.set_result, None)
        loop.run_until_complete(stop)
    finally:
        loop.run_until_complete(runner.cleanup())

if __name__ == "__main__":
    run()
