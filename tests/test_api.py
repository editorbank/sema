"""Интеграционные тесты API (требуют aiohttp и pytest-asyncio)."""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

aiohttp = pytest.importorskip("aiohttp")

from aiohttp.test_utils import TestClient, TestServer

from app.config import load_config
from app.main import make_app

KEY = "x" * 32
HEADERS = {"X-Api-Key": KEY}


@pytest.fixture
async def client():
    cfg = load_config({
        "SEMA_API_KEY": KEY,
        "SEMA_CREATE_INPUT": "query_string",
        "SEMA_CREATE_OUTPUT": "body_json",
        "SEMA_VERIFY_INPUT": "header",
        "SEMA_VERIFY_OUTPUT": "body_json",
        "SEMA_FORGET_INPUT": "query_string",
    })
    app = make_app(cfg)
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    yield client
    await server.close()


async def test_full_cycle(client):
    r = await client.get("/create?subject=vasya&meta=hello", headers=HEADERS)
    assert r.status == 200
    data = await r.json()
    sid = data["X-Session"]
    assert data["expires_in"] == 3600

    r = await client.get("/verify", headers={**HEADERS, "X-Session": sid})
    assert r.status == 200
    assert (await r.json())["subject"] == "vasya"
    assert r.headers["X-Remote-User"] == "vasya"

    r = await client.get("/forget?X-Session=" + sid, headers=HEADERS)
    assert r.status == 204

    r = await client.get("/forget?X-Session=" + sid, headers=HEADERS)
    assert r.status == 204  # идемпотентно

    r = await client.get("/verify", headers={**HEADERS, "X-Session": sid})
    assert r.status == 401


async def test_no_api_key(client):
    r = await client.get("/create?subject=vasya")
    assert r.status == 401
    r = await client.get("/verify")
    assert r.status == 401


async def test_unknown_path(client):
    r = await client.get("/nope")
    assert r.status == 404


async def test_wrong_method(client):
    r = await client.post("/verify", headers=HEADERS)
    assert r.status == 405


async def test_bad_sid_format(client):
    r = await client.get("/verify", headers={**HEADERS, "X-Session": "bad sid!"})
    assert r.status == 400


async def test_health(client):
    r = await client.get("/health")
    assert r.status == 200
    assert (await r.json())["status"] == "ok"


async def test_metrics(client):
    r = await client.get("/metrics")
    assert r.status == 200
    text = await r.text()
    assert "sema_sessions_active" in text
    assert "sema_requests_total" in text
