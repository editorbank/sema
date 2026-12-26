"""Интеграционные тесты API (ТЗ 1.0)."""
from __future__ import annotations

import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contextlib import asynccontextmanager

import pytest

aiohttp = pytest.importorskip("aiohttp")

from aiohttp.test_utils import TestClient, TestServer

from app.config import load_config
from app.main import make_app

KEY = "x" * 32
HEADERS = {"X-Api-Key": KEY}


@asynccontextmanager
async def start_app(over=None, clock=lambda: 1000.0):
    cfg = load_config({
        "SEMA_API_KEY": KEY,
        "SEMA_CREATE_INPUT": "header",
        "SEMA_CREATE_OUTPUT": "body_json",
        "SEMA_VERIFY_INPUT": "header",
        "SEMA_VERIFY_OUTPUT": "body_json",
        "SEMA_FORGET_INPUT": "header",
        "SEMA_FORGET_OUTPUT": "none",
        **(over or {}),
    })
    app = make_app(cfg)
    app["clock"] = clock
    async with TestClient(TestServer(app)) as client:
        yield client


@pytest.fixture
async def client():
    async with start_app() as c:
        yield c


async def create_session(client, subject="vasya", meta="hello"):
    r = await client.get("/create", headers={
        **HEADERS, "X-User": subject, "X-Meta": meta,
    })
    assert r.status == 200
    return await r.json()


async def create_sid(client, subject="vasya", meta="hello"):
    r = await client.get("/create", headers={
        **HEADERS, "X-User": subject, "X-Meta": meta,
    })
    assert r.status == 200
    if "Set-Cookie" in r.headers:
        return client.session.cookie_jar.filter_cookies(
            client.make_url("/")
        )["X-Session"].value
    if "X-Session" in r.headers:
        return r.headers["X-Session"]
    return (await r.json())["X-Session"]


async def test_full_cycle(client):
    data = await create_session(client)
    sid = data["X-Session"]
    assert data == {"X-Session": sid, "X-Ttl": 300, "X-User": "vasya", "X-Meta": "hello"}
    assert len(sid) >= 43

    r = await client.get("/verify", headers={**HEADERS, "X-Session": sid})
    assert r.status == 200
    assert await r.json() == data

    r = await client.get("/forget", headers={**HEADERS, "X-Session": sid})
    assert r.status == 204
    assert "Set-Cookie" not in r.headers

    r = await client.get("/forget", headers={**HEADERS, "X-Session": sid})
    assert r.status == 204

    r = await client.get("/verify", headers={**HEADERS, "X-Session": sid})
    assert r.status == 401
    assert await r.json() == {"error": "unauthorized"}


async def test_no_api_key(client):
    assert (await client.get("/create?X-User=vasya")).status == 401
    assert (await client.get("/verify")).status == 401
    assert (await client.get("/forget")).status == 401


async def test_custom_api_key_and_field_names():
    async with start_app({
        "SEMA_API_KEY_NAME": "X-Auth",
        "SEMA_SUBJECT_NAME": "Login",
        "SEMA_META_NAME": "Info",
        "SEMA_SID_NAME": "Sid",
        "SEMA_TTL_NAME": "Age",
        "SEMA_CREATE_OUTPUT": "header",
        "SEMA_VERIFY_OUTPUT": "header",
    }) as c:
        assert (await c.get("/create", headers={**HEADERS, "Login": "vasya"})).status == 401
        r = await c.get("/create", headers={"X-Auth": KEY, "Login": "vasya", "Info": "m"})
        assert r.status == 200
        sid = r.headers["Sid"]
        assert r.headers["Age"] == "300"
        assert r.headers["Login"] == "vasya"
        assert r.headers["Info"] == "m"
        r = await c.get("/verify", headers={"X-Auth": KEY, "Sid": sid})
        assert r.status == 200
        assert r.headers["Sid"] == sid
        assert r.headers["Login"] == "vasya"


async def test_unknown_path(client):
    assert (await client.get("/nope")).status == 404


async def test_wrong_method(client):
    assert (await client.post("/verify", headers=HEADERS)).status == 405


async def test_same_path_with_different_methods():
    over = {
        "SEMA_CREATE_PATH": "/session", "SEMA_CREATE_METHOD": "POST",
        "SEMA_VERIFY_PATH": "/session", "SEMA_VERIFY_METHOD": "PUT",
        "SEMA_FORGET_PATH": "/session", "SEMA_FORGET_METHOD": "DELETE",
    }
    async with start_app(over) as c:
        r = await c.post("/session", headers={**HEADERS, "X-User": "vasya"})
        assert r.status == 200
        sid = (await r.json())["X-Session"]

        r = await c.put("/session", headers={**HEADERS, "X-Session": sid})
        assert r.status == 200
        assert (await r.json())["X-User"] == "vasya"

        r = await c.delete("/session", headers={**HEADERS, "X-Session": sid})
        assert r.status == 204

        r = await c.get("/session", headers=HEADERS)
        assert r.status == 405
        assert await r.json() == {"error": "method_not_allowed"}

        text = await (await c.get("/metrics")).text()
        assert 'sema_requests_total{code="200",kind="create"} 1' in text
        assert 'sema_requests_total{code="200",kind="verify"} 1' in text
        assert 'sema_requests_total{code="204",kind="forget"} 1' in text
        assert 'sema_requests_total{code="405",kind="other"} 1' in text
        assert "sema_verify_hits_total 1" in text
        assert "sema_forget_total 1" in text


async def test_bad_sid_format(client):
    r = await client.get("/verify", headers={**HEADERS, "X-Session": "bad sid!"})
    assert r.status == 400
    assert await r.json() == {"error": "bad_request"}
    r = await client.get("/forget", headers={**HEADERS, "X-Session": "bad sid!"})
    assert r.status == 400


async def test_health(client):
    r = await client.get("/health")
    assert r.status == 200
    assert await r.json() == {"status": "ok"}


async def test_metrics(client):
    data = await create_session(client)
    await client.get("/verify", headers={**HEADERS, "X-Session": data["X-Session"]})
    await client.get("/verify", headers={**HEADERS, "X-Session": "unknown-sid"})
    await client.get("/verify", headers={"X-Api-Key": "wrong"})
    await client.get("/verify", headers={**HEADERS, "X-Session": "bad sid!"})
    r = await client.get("/metrics")
    assert r.status == 200
    text = await r.text()
    assert "sema_verify_hits_total 1" in text
    assert "sema_verify_misses_total 1" in text
    assert 'sema_requests_total{code="400",kind="verify"} 1' in text
    assert 'sema_requests_total{code="401",kind="verify"} 2' in text
    assert "sema_sessions_active 1" in text
    assert "sema_request_seconds_count" in text


@pytest.mark.parametrize("verify_input, make_kwargs", [
    ("header", lambda sid: {"headers": {**HEADERS, "X-Session": sid}}),
    ("query_string", lambda sid: {"headers": HEADERS, "params": {"X-Session": sid}}),
    ("cookie", lambda sid: {"headers": HEADERS, "cookies": {"X-Session": sid}}),
    ("body_json", lambda sid: {
        "headers": {**HEADERS, "Content-Type": "application/json"},
        "data": json.dumps({"X-Session": sid}),
    }),
])
async def test_verify_inputs_and_missing_sid(verify_input, make_kwargs):
    method = "POST" if verify_input == "body_json" else "GET"
    over = {"SEMA_VERIFY_INPUT": verify_input}
    if method == "POST":
        over["SEMA_VERIFY_METHOD"] = "POST"
    async with start_app(over) as c:
        data = await create_session(c)
        sid = data["X-Session"]
        empty = make_kwargs("")
        r = await getattr(c, method.lower())("/verify", **empty)
        assert r.status == 401
        r = await getattr(c, method.lower())("/verify", **make_kwargs(sid))
        assert r.status == 200
        assert (await r.json())["X-Session"] == sid


@pytest.mark.parametrize("body", [None, 123, "abc", {"X-Session": None}, {"X-Session": 42}])
async def test_verify_body_json_non_string_or_null_sid_is_400(body):
    async with start_app({
        "SEMA_VERIFY_METHOD": "POST",
        "SEMA_VERIFY_INPUT": "body_json",
    }) as c:
        data = {"X-Session": 123} if body is None else body
        r = await c.post("/verify", headers={
            **HEADERS, "Content-Type": "application/json",
        }, data=json.dumps(data))
        assert r.status == 400
        text = await (await c.get("/metrics")).text()
        assert "sema_verify_misses_total 0" in text


async def test_verify_and_forget_bad_json_body_is_400():
    async with start_app({
        "SEMA_VERIFY_METHOD": "POST",
        "SEMA_VERIFY_INPUT": "body_json",
        "SEMA_FORGET_METHOD": "POST",
        "SEMA_FORGET_INPUT": "body_json",
    }) as c:
        h = {**HEADERS, "Content-Type": "application/json"}
        assert (await c.post("/verify", headers=h, data="{bad")).status == 400
        assert (await c.post("/forget", headers=h, data="[]")).status == 400


async def test_ttl_extension_and_limit():
    now = [1000.0]
    async with start_app({
        "SEMA_TTL_DEFAULT": "60",
        "SEMA_TTL_LIMIT": "120",
    }, clock=lambda: now[0]) as c:
        data = await create_session(c)
        sid = data["X-Session"]
        now[0] += 30
        r = await c.get("/verify", headers={**HEADERS, "X-Session": sid})
        assert r.status == 200
        assert (await r.json())["X-Ttl"] == 60

        now[0] += 59
        r = await c.get("/verify", headers={**HEADERS, "X-Session": sid})
        assert r.status == 200
        assert (await r.json())["X-Ttl"] == 31

        now[0] += 31
        r = await c.get("/verify", headers={**HEADERS, "X-Session": sid})
        assert r.status == 401
        assert "sema_sessions_active 0" in await (await c.get("/metrics")).text()


async def test_verify_ttl_not_reduced_by_float_rounding():
    async with start_app(clock=lambda: 724.004) as c:
        data = await create_session(c)
        r = await c.get("/verify", headers={**HEADERS, "X-Session": data["X-Session"]})
        assert r.status == 200
        assert (await r.json())["X-Ttl"] == 300


@pytest.mark.parametrize("output, expect_cookie, expect_body, expect_headers", [
    ("header", False, False, True),
    ("body_json", False, True, False),
    ("cookie", True, False, False),
    ("cookie_and_header", True, False, True),
    ("cookie_and_body_json", True, True, False),
])
async def test_create_outputs(output, expect_cookie, expect_body, expect_headers):
    async with start_app({"SEMA_CREATE_OUTPUT": output}) as c:
        r = await c.get("/create", headers={**HEADERS, "X-User": "vasya", "X-Meta": "hello"})
        assert r.status == 200
        assert ("Set-Cookie" in r.headers) is expect_cookie
        body = await r.json() if expect_body else {}
        if expect_cookie:
            sc = r.headers["Set-Cookie"]
            assert "HttpOnly" in sc and "SameSite=Lax" in sc and "Path=/" in sc
            assert "Max-Age=300" in sc
            sid = c.session.cookie_jar.filter_cookies(c.make_url("/"))["X-Session"].value
        else:
            sid = body.get("X-Session") or r.headers.get("X-Session")
        assert sid and len(sid) >= 43
        if output == "body_json":
            assert body == {"X-Session": sid, "X-Ttl": 300, "X-User": "vasya", "X-Meta": "hello"}
        if output == "header":
            assert r.headers["X-Session"] == sid
            assert r.headers["X-Ttl"] == "300"
            assert r.headers["X-User"] == "vasya"
            assert r.headers["X-Meta"] == "hello"
        if output == "cookie_and_header":
            assert "X-Session" not in r.headers and "X-Ttl" not in r.headers
            assert r.headers["X-User"] == "vasya" and r.headers["X-Meta"] == "hello"
        if output == "cookie_and_body_json":
            assert body == {"X-User": "vasya", "X-Meta": "hello"}


@pytest.mark.parametrize("output, expect_cookie, expect_body, expect_headers", [
    ("header", False, False, True),
    ("body_json", False, True, False),
    ("cookie", True, False, False),
    ("cookie_and_header", True, False, True),
    ("cookie_and_body_json", True, True, False),
])
async def test_verify_outputs(output, expect_cookie, expect_body, expect_headers):
    async with start_app({"SEMA_VERIFY_OUTPUT": output}) as c:
        data = await create_session(c)
        sid = data["X-Session"]
        r = await c.get("/verify", headers={**HEADERS, "X-Session": sid})
        assert r.status == 200
        assert ("Set-Cookie" in r.headers) is expect_cookie
        body = await r.json() if expect_body else {}
        if output == "header":
            assert r.headers["X-Session"] == sid
            assert r.headers["X-Ttl"] == "300"
            assert r.headers["X-User"] == "vasya"
            assert r.headers["X-Meta"] == "hello"
        elif output == "body_json":
            assert body == data
        elif output == "cookie":
            assert "Max-Age=300" in r.headers["Set-Cookie"]
            assert body == {}
            assert "X-User" not in r.headers
        elif output == "cookie_and_header":
            assert f"X-Session={sid};" in r.headers["Set-Cookie"]
            assert r.headers["X-User"] == "vasya" and r.headers["X-Meta"] == "hello"
            assert "X-Session" not in r.headers and "X-Ttl" not in r.headers
        elif output == "cookie_and_body_json":
            assert f"X-Session={sid};" in r.headers["Set-Cookie"]
            assert body == {"X-User": "vasya", "X-Meta": "hello"}


@pytest.mark.parametrize("create_output, verify_output, reset_on_session_401", [
    ("cookie", "cookie", True),
    ("body_json", "cookie_and_header", True),
    ("body_json", "body_json", False),
])
async def test_verify_401_cookie_reset(create_output, verify_output, reset_on_session_401):
    async with start_app({
        "SEMA_CREATE_OUTPUT": create_output,
        "SEMA_VERIFY_INPUT": "cookie",
        "SEMA_VERIFY_OUTPUT": verify_output,
    }) as c:
        cookies = {"X-Session": "unknown-sid-not-in-storage"}
        r = await c.get("/verify", headers=HEADERS, cookies=cookies)
        assert r.status == 401
        assert ("Set-Cookie" in r.headers) is reset_on_session_401
        if reset_on_session_401:
            assert 'X-Session=""; Max-Age=0' in r.headers["Set-Cookie"]
        r = await c.get("/verify", headers={"X-Api-Key": "wrong"}, cookies=cookies)
        assert r.status == 401
        assert "Set-Cookie" not in r.headers


async def test_cookie_secure_flag():
    async with start_app({
        "SEMA_CREATE_OUTPUT": "cookie",
        "SEMA_COOKIE_SECURE": "true",
    }) as c:
        r = await c.get("/create", headers={**HEADERS, "X-User": "vasya"})
        assert r.status == 200
        assert "Secure" in r.headers["Set-Cookie"]


@pytest.mark.parametrize("forget_input, make_kwargs", [
    ("header", lambda sid: {"headers": {**HEADERS, "X-Session": sid}}),
    ("query_string", lambda sid: {"headers": HEADERS, "params": {"X-Session": sid}}),
    ("cookie", lambda sid: {"headers": HEADERS, "cookies": {"X-Session": sid}}),
    ("body_json", lambda sid: {
        "headers": {**HEADERS, "Content-Type": "application/json"},
        "data": json.dumps({"X-Session": sid}),
    }),
])
async def test_forget_inputs_idempotent(forget_input, make_kwargs):
    method = "POST" if forget_input == "body_json" else "GET"
    over = {"SEMA_FORGET_INPUT": forget_input}
    if method == "POST":
        over["SEMA_FORGET_METHOD"] = "POST"
    async with start_app(over) as c:
        data = await create_session(c)
        sid = data["X-Session"]
        for _ in range(2):
            r = await getattr(c, method.lower())("/forget", **make_kwargs(sid))
            assert r.status == 204
        r = await getattr(c, method.lower())("/forget", **make_kwargs(""))
        assert r.status == 204


@pytest.mark.parametrize("forget_output, expect_reset", [("cookie", True), ("none", False)])
async def test_forget_output_cookie_reset(forget_output, expect_reset):
    async with start_app({
        "SEMA_CREATE_OUTPUT": "cookie",
        "SEMA_FORGET_OUTPUT": forget_output,
    }) as c:
        r = await c.get("/create", headers={**HEADERS, "X-User": "vasya"})
        assert r.status == 200
        sid = c.session.cookie_jar.filter_cookies(c.make_url("/"))["X-Session"].value

        r = await c.get("/forget", headers=HEADERS)
        assert r.status == 204
        stored = c.session.cookie_jar.filter_cookies(c.make_url("/")).get("X-Session")
        if expect_reset:
            assert 'X-Session=""; Max-Age=0' in r.headers["Set-Cookie"]
            assert stored is None or stored.value == ""
        else:
            assert "Set-Cookie" not in r.headers
            assert stored is not None and stored.value == sid


@pytest.mark.parametrize("body", [
    {"X-User": 123},
    {"X-User": None},
    {"X-User": ["vasya"]},
    {"X-User": "vasya", "X-Meta": 123},
    {"X-User": "vasya", "X-Meta": None},
    {"X-User": "vasya", "X-Meta": {"a": 1}},
    {"X-User": "  "},
])
async def test_create_validation_is_400(body):
    async with start_app({
        "SEMA_CREATE_METHOD": "POST",
        "SEMA_CREATE_INPUT": "body_json",
    }) as c:
        r = await c.post("/create", headers={
            **HEADERS, "Content-Type": "application/json",
        }, data=json.dumps(body))
        assert r.status == 400
        assert await r.json() == {"error": "bad_request"}


async def test_create_absent_meta_is_empty_string():
    async with start_app({
        "SEMA_CREATE_METHOD": "POST",
        "SEMA_CREATE_INPUT": "body_json",
    }) as c:
        r = await c.post("/create", headers={
            **HEADERS, "Content-Type": "application/json",
        }, data=json.dumps({"X-User": "vasya"}))
        assert r.status == 200
        sid = (await r.json())["X-Session"]
        r = await c.get("/verify", headers={**HEADERS, "X-Session": sid})
        assert r.status == 200
        assert await r.json() == {
            "X-Session": sid, "X-Ttl": 300, "X-User": "vasya", "X-Meta": "",
        }


@pytest.mark.parametrize("create_input", ["header", "query_string", "body_json"])
async def test_create_inputs(create_input):
    method = "POST" if create_input == "body_json" else "GET"
    over = {"SEMA_CREATE_INPUT": create_input}
    if method == "POST":
        over["SEMA_CREATE_METHOD"] = "POST"
    async with start_app(over) as c:
        if create_input == "header":
            kwargs = {"headers": {**HEADERS, "X-User": "u", "X-Meta": "m"}}
        elif create_input == "query_string":
            kwargs = {"headers": HEADERS, "params": {"X-User": "u", "X-Meta": "m"}}
        else:
            kwargs = {
                "headers": {**HEADERS, "Content-Type": "application/json"},
                "data": json.dumps({"X-User": "u", "X-Meta": "m"}),
            }
        r = await getattr(c, method.lower())("/create", **kwargs)
        assert r.status == 200
        sid = (await r.json())["X-Session"]
        r = await c.get("/verify", headers={**HEADERS, "X-Session": sid})
        assert (await r.json())["X-User"] == "u"
