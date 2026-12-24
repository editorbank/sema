"""Интеграционные тесты API (требуют aiohttp и pytest-asyncio)."""
from __future__ import annotations

import json, os, sys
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
    await client.close()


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


async def test_verify_cookie_and_header_keeps_sid():
    cfg = load_config({
        "SEMA_API_KEY": KEY,
        "SEMA_CREATE_INPUT": "header",
        "SEMA_CREATE_OUTPUT": "cookie",
        "SEMA_VERIFY_INPUT": "cookie",
        "SEMA_VERIFY_OUTPUT": "cookie_and_header",
        "SEMA_FORGET_INPUT": "cookie",
    })
    async with TestClient(TestServer(make_app(cfg))) as client:
        r = await client.get("/create", headers={**HEADERS, "subject": "vasya", "meta": "hello"})
        assert r.status == 200
        sid = client.session.cookie_jar.filter_cookies(client.make_url("/"))["X-Session"].value
        assert sid != ""

        r = await client.get("/verify", headers=HEADERS)
        assert r.status == 200
        assert r.headers["X-Remote-User"] == "vasya"
        assert r.headers["X-Session-Meta"] == "hello"
        assert f"X-Session={sid};" in r.headers["Set-Cookie"]
        assert client.session.cookie_jar.filter_cookies(client.make_url("/"))["X-Session"].value == sid

        r = await client.get("/verify", headers=HEADERS)
        assert r.status == 200
        assert r.headers["X-Remote-User"] == "vasya"

        r = await client.get("/forget", headers=HEADERS)
        assert r.status == 204

        r = await client.get("/verify", headers=HEADERS)
        assert r.status == 401
        assert r.cookies["X-Session"].value == ""
        assert "Max-Age=0" in r.headers["Set-Cookie"]


@pytest.mark.parametrize("body", [
    {"subject": 123},
    {"subject": None},
    {"subject": ["vasya"]},
    {"subject": "vasya", "meta": 123},
    {"subject": "vasya", "meta": None},
    {"subject": "vasya", "meta": {"a": 1}},
])
async def test_create_non_string_subject_or_meta_is_400(body):
    cfg = load_config({
        "SEMA_API_KEY": KEY,
        "SEMA_CREATE_METHOD": "POST",
        "SEMA_CREATE_INPUT": "body_json",
        "SEMA_CREATE_OUTPUT": "body_json",
    })
    async with TestClient(TestServer(make_app(cfg))) as client:
        r = await client.post(
            "/create",
            headers={**HEADERS, "Content-Type": "application/json"},
            data=json.dumps(body),
        )
        assert r.status == 400
        assert await r.json() == {"error": "bad_request"}


async def test_create_absent_meta_is_empty_string():
    cfg = load_config({
        "SEMA_API_KEY": KEY,
        "SEMA_CREATE_METHOD": "POST",
        "SEMA_CREATE_INPUT": "body_json",
        "SEMA_CREATE_OUTPUT": "body_json",
        "SEMA_VERIFY_INPUT": "header",
        "SEMA_VERIFY_OUTPUT": "body_json",
    })
    async with TestClient(TestServer(make_app(cfg))) as client:
        r = await client.post(
            "/create",
            headers={**HEADERS, "Content-Type": "application/json"},
            data=json.dumps({"subject": "vasya"}),
        )
        assert r.status == 200
        sid = (await r.json())["X-Session"]

        r = await client.get("/verify", headers={**HEADERS, "X-Session": sid})
        assert r.status == 200
        assert await r.json() == {"subject": "vasya", "meta": ""}


@pytest.mark.parametrize("forget_output, expect_reset", [
    ("cookie", True),
    ("none", False),
])
async def test_forget_output_cookie_reset(forget_output, expect_reset):
    cfg = load_config({
        "SEMA_API_KEY": KEY,
        "SEMA_CREATE_INPUT": "header",
        "SEMA_CREATE_OUTPUT": "cookie",
        "SEMA_VERIFY_INPUT": "cookie",
        "SEMA_VERIFY_OUTPUT": "header",
        "SEMA_FORGET_INPUT": "cookie",
        "SEMA_FORGET_OUTPUT": forget_output,
    })
    async with TestClient(TestServer(make_app(cfg))) as client:
        r = await client.get("/create", headers={**HEADERS, "subject": "vasya"})
        assert r.status == 200
        sid = client.session.cookie_jar.filter_cookies(client.make_url("/"))["X-Session"].value

        r = await client.get("/forget", headers=HEADERS)
        assert r.status == 204
        stored = client.session.cookie_jar.filter_cookies(client.make_url("/")).get("X-Session")
        if expect_reset:
            assert "Set-Cookie" in r.headers
            assert r.cookies["X-Session"].value == ""
            assert "Max-Age=0" in r.headers["Set-Cookie"]
            assert stored is None or stored.value == ""
        else:
            assert "Set-Cookie" not in r.headers
            assert stored is not None and stored.value == sid


@pytest.mark.parametrize("cookies, expect_reset", [
    ({"X-Session": ""}, True),
    ({}, True),
    ({"X-Session": "unknown-sid-not-in-storage"}, True),
])
async def test_forget_empty_or_unknown_cookie_is_204(cookies, expect_reset):
    cfg = load_config({
        "SEMA_API_KEY": KEY,
        "SEMA_FORGET_INPUT": "cookie",
        "SEMA_FORGET_OUTPUT": "cookie",
    })
    async with TestClient(TestServer(make_app(cfg))) as client:
        r = await client.get("/forget", headers=HEADERS, cookies=cookies)
        assert r.status == 204
        assert expect_reset
        assert "Set-Cookie" in r.headers
        assert r.cookies["X-Session"].value == ""
        assert "Max-Age=0" in r.headers["Set-Cookie"]
