import asyncio
import time

import pytest


API = {"X-Api-Key": "k" * 32}


async def test_create_and_verify_default_modes(make_client):
    # defaults: create input=header, output=cookie; verify input=cookie, output=header
    c = await make_client()
    r = await c.get("/create", headers={**API, "subject": "vasya", "meta": "m1"})
    assert r.status == 200
    # cookie set
    cookies = r.cookies
    assert "X-Session" in cookies
    sid = cookies["X-Session"].value
    assert sid

    r2 = await c.get("/verify", headers=API, cookies={"X-Session": sid})
    assert r2.status == 200
    assert r2.headers.get("X-Remote-User") == "vasya"
    # default verify output is header only, no json body required but aiohttp gives empty; meta not exposed
    text = await r2.text()
    assert text == ""


async def test_verify_body_json_output(make_client):
    c = await make_client(SEMA_VERIFY_OUTPUT="body_json")
    r = await c.get("/create", headers={**API, "subject": "u1", "meta": "info"})
    sid = r.cookies["X-Session"].value
    r2 = await c.get("/verify", headers=API, cookies={"X-Session": sid})
    assert r2.status == 200
    data = await r2.json()
    assert data["subject"] == "u1"
    assert data["meta"] == "info"
    assert r2.headers.get("X-Remote-User") == "u1"


async def test_forget_idempotent(make_client):
    c = await make_client()
    r = await c.get("/create", headers={**API, "subject": "vasya"})
    sid = r.cookies["X-Session"].value
    r2 = await c.get("/forget", headers=API, cookies={"X-Session": sid})
    assert r2.status == 204
    r3 = await c.get("/forget", headers=API, cookies={"X-Session": sid})
    assert r3.status == 204
    r4 = await c.get("/verify", headers=API, cookies={"X-Session": sid})
    assert r4.status == 401


async def test_unauthorized_no_key(make_client):
    c = await make_client()
    r = await c.get("/create", headers={"subject": "vasya"})
    assert r.status == 401
    assert (await r.json())["error"] == "unauthorized"


async def test_verify_missing_sid_is_401(make_client):
    c = await make_client()
    r = await c.get("/verify", headers=API)
    assert r.status == 401


async def test_verify_bad_sid_too_long_is_400(make_client):
    c = await make_client(SEMA_SID_MAX_LEN="8")
    r = await c.get("/verify", headers=API, cookies={"X-Session": "toolongvalue"})
    assert r.status == 400


async def test_forget_bad_sid_is_400(make_client):
    c = await make_client()
    r = await c.get("/forget", headers=API, cookies={"X-Session": "!!!"})
    assert r.status == 400


async def test_method_not_allowed(make_client):
    c = await make_client()
    r = await c.post("/create", headers=API)
    assert r.status == 405
    assert (await r.json())["error"] == "method_not_allowed"


async def test_not_found(make_client):
    c = await make_client()
    r = await c.get("/nope")
    assert r.status == 404


async def test_health_and_metrics(make_client):
    c = await make_client()
    r = await c.get("/health")
    assert r.status == 200
    assert (await r.json())["status"] == "ok"
    r2 = await c.get("/metrics")
    assert r2.status == 200
    text = await r2.text()
    assert "sema_sessions_active" in text
    assert "sema_requests_total" in text


async def test_create_body_json_input_output(make_client):
    c = await make_client(SEMA_CREATE_INPUT="body_json", SEMA_CREATE_OUTPUT="body_json", SEMA_CREATE_METHOD="POST")
    r = await c.post("/create", headers={**API, "Content-Type": "application/json"}, json={"subject": "vasya", "meta": "m"})
    assert r.status == 200
    data = await r.json()
    assert "X-Session" in data
    assert data["expires_in"] == 3600


async def test_ttl_expiry(make_client):
    c = await make_client(SEMA_TTL_DEFAULT="1")
    r = await c.get("/create", headers={**API, "subject": "vasya"})
    sid = r.cookies["X-Session"].value
    await asyncio.sleep(1.1)
    r2 = await c.get("/verify", headers=API, cookies={"X-Session": sid})
    assert r2.status == 401


async def test_lru_eviction(make_client):
    c = await make_client(SEMA_MEMORY_SIZE="2")
    sids = []
    for name in ["a", "b", "c"]:
        r = await c.get("/create", headers={**API, "subject": name})
        sids.append(r.cookies["X-Session"].value)
    # first should be evicted
    r = await c.get("/verify", headers=API, cookies={"X-Session": sids[0]})
    assert r.status == 401
    r = await c.get("/verify", headers=API, cookies={"X-Session": sids[2]})
    assert r.status == 200


async def test_verify_extends_ttl(make_client):
    c = await make_client(SEMA_TTL_DEFAULT="2")
    r = await c.get("/create", headers={**API, "subject": "vasya"})
    sid = r.cookies["X-Session"].value
    await asyncio.sleep(1.2)
    r2 = await c.get("/verify", headers=API, cookies={"X-Session": sid})
    assert r2.status == 200
    await asyncio.sleep(1.2)
    r3 = await c.get("/verify", headers=API, cookies={"X-Session": sid})
    assert r3.status == 200


async def test_bad_json_body(make_client):
    c = await make_client(SEMA_CREATE_INPUT="body_json", SEMA_CREATE_METHOD="POST")
    r = await c.post("/create", headers={**API, "Content-Type": "application/json"}, data="{oops")
    assert r.status == 400
