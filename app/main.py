import asyncio, logging, signal
from aiohttp import web
from app.config import load_config
from app.storage.memory import MemoryStorage
from app.handlers import create, verify, forget, health, metrics as metrics_handler

log = logging.getLogger("sema")

def _route(app, path, method, handler):
    if not path:
        return
    app.router.add_route(method, path, handler)

def run():
    cfg = load_config()
    logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    app = web.Application(logger=log)
    app["config"] = cfg
    app["storage"] = MemoryStorage(cfg.memory_size)

    _route(app, cfg.create_path, cfg.create_method, create.handle)
    _route(app, cfg.verify_path, cfg.verify_method, verify.handle)
    _route(app, cfg.forget_path, cfg.forget_method, forget.handle)
    if cfg.health_path:
        app.router.add_get(cfg.health_path, health.handle)
    if cfg.metrics_path:
        app.router.add_get(cfg.metrics_path, metrics_handler.handle)

    runner = web.AppRunner(app, access_log=None)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(runner.setup())
    site = web.TCPSite(runner, "0.0.0.0", cfg.port)
    loop.run_until_complete(site.start())

    stop = loop.create_future()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set_result, None)
    loop.run_until_complete(stop)
    loop.run_until_complete(runner.cleanup())
