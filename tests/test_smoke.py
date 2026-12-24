"""Смоук-тест SeMa: TestServer в том же event loop, base URL — строка.
Запуск: python -m pytest tests/test_smoke.py -v
"""
import json, time, asyncio, socket
import pytest
from aiohttp import web, ClientSession
from aiohttp.test_utils import TestServer
from app.config import load_config
from app.main import build_app

KEY = "k" * 32

def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

@pytest.fixture
def cfg(monkeypatch):
    monkeypatch.setenv("SEMA_API_KEY", KEY)
    monkeypatch.setenv("SEMA_PORT", str(_free_port()))
    monkeypatch.setenv("SEMA_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("SEMA_CREATE_PATH", "/create")
    monkeypatch.setenv("SEMA_VERIFY_PATH", "/verify")
    monkeypatch.setenv("SEMA_FORGET_PATH", "/forget")
    monkeypatch.setenv("SEMA_HEALTH_PATH", "/health")
    monkeypatch.setenv("SEMA_METRICS_PATH", "/metrics")
    monkeypatch.setenv("SEMA_CREATE_INPUT", "header")
    monkeypatch.setenv("SEMA_CREATE_OUTPUT", "cookie")
    monkeypatch.setenv("SEMA_VERIFY_INPUT", "cookie")
    monkeypatch.setenv("SEMA_VERIFY_OUTPUT", "header")
    monkeypatch.setenv("SEMA_FORGET_INPUT", "cookie")
    return load_config()

@pytest.fixture
async def server(cfg):
    """build_app(cfg) кладёт app["storage"] ДО start — KeyError невозможен.
    yield'ит str(srv.make_url("")): make_url возвращает aiohttp.typedefs.URL,
    у которого нет .rstrip(); str(URL) даёт обычный http://127.0.0.1:<port>."""
    app = build_app(cfg)
    async with TestServer(app) as srv:
        yield str(srv.make_url("")).rstrip("/")

@pytest.mark.asyncio
async def test_smoke_full_cycle(server):
    base = server
    async with ClientSession() as s:
        async with s.get(f"{base}/create", headers={"X-Api-Key": KEY, "subject": "vasya"}) as r:
            assert r.status == 200
            cookie = r.headers.get("Set-Cookie", "")
            assert "X-Session=" in cookie
            assert "HttpOnly" in cookie
            sid = cookie.split("X-Session=")[1].split(";")[0]

        async with s.get(f"{base}/verify", headers={"X-Api-Key": KEY},
                         cookies={"X-Session": sid}) as r:
            assert r.status == 200
            assert r.headers.get("X-Remote-User") == "vasya"

        async with s.get(f"{base}/forget", headers={"X-Api-Key": KEY},
                         cookies={"X-Session": sid}) as r:
            assert r.status == 204

        async with s.get(f"{base}/verify", headers={"X-Api-Key": KEY},
                         cookies={"X-Session": sid}) as r:
            assert r.status == 401
            assert await r.json() == {"error": "unauthorized"}

@pytest.mark.asyncio
async def test_smoke_health_metrics(server):
    base = server
    async with ClientSession() as s:
        async with s.get(f"{base}/health") as r:
            assert r.status == 200
            assert await r.json() == {"status": "ok"}
            assert r.headers.get("Content-Type", "").startswith("application/json")

        async with s.get(f"{base}/metrics") as r:
            assert r.status == 200
            body = await r.text()
            assert "sema_requests_total" in body
            assert r.headers.get("Content-Type", "").startswith("text/plain")

@pytest.mark.asyncio
async def test_smoke_404_and_405(server):
    base = server
    async with ClientSession() as s:
        async with s.get(f"{base}/nope") as r:
            assert r.status == 404
            assert r.headers.get("Content-Type", "").startswith("application/json")
            assert await r.json() == {"error": "not_found"}

        async with s.post(f"{base}/health") as r:
            assert r.status == 405
            assert r.headers.get("Content-Type", "").startswith("application/json")
            assert await r.json() == {"error": "method_not_allowed"}

@pytest.mark.asyncio
async def test_smoke_bad_key(server):
    base = server
    async with ClientSession() as s:
        async with s.get(f"{base}/create", headers={"X-Api-Key": "x"*32, "subject": "vasya"}) as r:
            assert r.status == 401

@pytest.mark.asyncio
async def test_smoke_bad_json_body(server):
    base = server
    async with ClientSession() as s:
        r = await s.get(f"{base}/create", headers={"X-Api-Key": KEY, "Content-Type": "application/json"},
                        data=b"{not json")
        assert r.status == 400
        assert await r.json() == {"error": "bad_request"}
