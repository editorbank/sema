import json, time, asyncio
import pytest
from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase, unittest_run_loop

KEY = "k" * 32

class DummyStorage:
    def __init__(self):
        self.d = {}
        self.extended = []
    def put(self, sid, subject, meta, ca, ttl):
        self.d[sid] = [subject, meta, ca, ca + ttl]
    def get(self, sid):
        v = self.d.get(sid)
        if v is None:
            return None
        if v[3] <= time.monotonic():
            del self.d[sid]
            return None
        return tuple(v)
    def extend(self, sid, exp):
        v = self.d.get(sid)
        if v is None or v[3] <= time.monotonic():
            if v is not None:
                del self.d[sid]
            return False
        v[3] = exp
        self.extended.append(sid)
        return True
    def delete(self, sid):
        self.d.pop(sid, None)

def make_cfg(**kw):
    """Те же имена полей, что в app.config.Config — иначе AttributeError -> 500."""
    base = dict(
        api_key=KEY, cookie_secure=False,
        create_input="header", create_method="GET", create_output="cookie",
        create_path="/create", forget_input="header", forget_method="GET",
        forget_path="/forget", health_path="/health", log_level="INFO",
        memory_size=10000, meta_max_len=4096, meta_name="meta",
        metrics_path="/metrics", port=8080, sid_max_len=64, sid_name="X-Session",
        subject_max_len=256, subject_name="subject",
        ttl_default=3600, ttl_limit=0,
        verify_input="cookie", verify_method="GET", verify_output="header",
        verify_path="/verify",
    )
    base.update(kw)
    return type("C", (), base)()

class Base(AioHTTPTestCase):
    def setUp(self):
        super().setUp()
        self.store = DummyStorage()

    async def get_application(self):
        self.cfg = make_cfg()
        app = web.Application()
        app["config"] = self.cfg
        app["storage"] = self.store
        from app.handlers.create import handle as create_h
        from app.handlers.verify import handle as verify_h
        from app.handlers.forget import handle as forget_h
        from app.handlers.health import handle as health_h
        from app.handlers.metrics import handle as metrics_h
        app.router.add_get("/create", create_h)
        app.router.add_get("/verify", verify_h)
        app.router.add_get("/forget", forget_h)
        app.router.add_get("/health", health_h)
        app.router.add_get("/metrics", metrics_h)
        return app

class TestHealth(Base):
    @unittest_run_loop
    async def test_health(self):
        r = await self.client.request("GET", "/health")
        assert r.status == 200
        assert await r.json() == {"status": "ok"}

class TestCreateInputs(Base):
    @unittest_run_loop
    async def test_header(self):
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "vasya"})
        assert r.status == 200

    @unittest_run_loop
    async def test_cookie(self):
        self.cfg.create_input = "cookie"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY}, cookies={"subject": "vasya"})
        assert r.status == 200

    @unittest_run_loop
    async def test_query_string(self):
        self.cfg.create_input = "query_string"
        r = await self.client.request("GET", "/create?subject=vasya", headers={"X-Api-Key": KEY})
        assert r.status == 200

    @unittest_run_loop
    async def test_body_json(self):
        self.cfg.create_input = "body_json"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "Content-Type": "application/json"},
                                     data=json.dumps({"subject": "vasya"}).encode())
        assert r.status == 200

    @unittest_run_loop
    async def test_body_json_bad_json(self):
        self.cfg.create_input = "body_json"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY}, data=b"{not json")
        assert r.status == 400

    @unittest_run_loop
    async def test_empty_body_400(self):
        self.cfg.create_input = "body_json"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY})
        assert r.status == 400

class TestCreateOutputs(Base):
    @unittest_run_loop
    async def test_body_json(self):
        self.cfg.create_output = "body_json"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "vasya"})
        assert r.status == 200
        body = await r.json()
        assert "X-Session" in body and "expires_in" in body

    @unittest_run_loop
    async def test_header(self):
        self.cfg.create_output = "header"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "vasya"})
        assert r.status == 200
        assert r.headers.get("X-Session", "") != ""

    @unittest_run_loop
    async def test_cookie(self):
        self.cfg.create_output = "cookie"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "vasya"})
        assert r.status == 200
        assert "Set-Cookie" in r.headers

    @unittest_run_loop
    async def test_cookie_and_header(self):
        self.cfg.create_output = "cookie_and_header"
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "vasya"})
        assert r.status == 200
        assert "Set-Cookie" in r.headers
        assert "expires_in" in r.headers

class TestCreateErrors(Base):
    @unittest_run_loop
    async def test_no_key(self):
        r = await self.client.request("GET", "/create", headers={"subject": "vasya"})
        assert r.status == 401

    @unittest_run_loop
    async def test_wrong_key(self):
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": "x"*32, "subject": "vasya"})
        assert r.status == 401

    @unittest_run_loop
    async def test_empty_subject(self):
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "   "})
        assert r.status == 400

    @unittest_run_loop
    async def test_subject_too_long(self):
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "a"*257})
        assert r.status == 400

    @unittest_run_loop
    async def test_meta_too_long(self):
        r = await self.client.request("GET", "/create", headers={"X-Api-Key": KEY, "subject": "vasya", "meta": "m"*4097})
        assert r.status == 400

class TestVerifyInputs(Base):
    def setUp(self):
        super().setUp()
        self.store.put("abc-1234", "vasya", "m", time.monotonic(), 3600)

    @unittest_run_loop
    async def test_cookie(self):
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "abc-1234"})
        assert r.status == 200

    @unittest_run_loop
    async def test_header(self):
        self.cfg.verify_input = "header"
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY, "X-Session": "abc-1234"})
        assert r.status == 200

    @unittest_run_loop
    async def test_query_string(self):
        self.cfg.verify_input = "query_string"
        r = await self.client.request("GET", "/verify?X-Session=abc-1234", headers={"X-Api-Key": KEY})
        assert r.status == 200

    @unittest_run_loop
    async def test_body_json(self):
        self.cfg.verify_input = "body_json"
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY, "Content-Type": "application/json"},
                                     data=json.dumps({"X-Session": "abc-1234"}).encode())
        assert r.status == 200

class TestVerifyOutputs(Base):
    def setUp(self):
        super().setUp()
        self.store.put("abc-1234", "vasya", "m", time.monotonic(), 3600)

    @unittest_run_loop
    async def test_header(self):
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "abc-1234"})
        assert r.status == 200
        assert r.headers.get("X-Remote-User") == "vasya"

    @unittest_run_loop
    async def test_body_json(self):
        self.cfg.verify_output = "body_json"
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "abc-1234"})
        assert r.status == 200
        body = await r.json()
        assert body.get("subject") == "vasya"
        assert r.headers.get("X-Remote-User") == "vasya"

    @unittest_run_loop
    async def test_cookie_and_header(self):
        self.cfg.verify_output = "cookie_and_header"
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "abc-1234"})
        assert r.status == 200
        assert r.headers.get("X-Session-Meta") == "m"
        assert "Set-Cookie" in r.headers

    @unittest_run_loop
    async def test_cookie_and_body_json(self):
        self.cfg.verify_output = "cookie_and_body_json"
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "abc-1234"})
        assert r.status == 200
        body = await r.json()
        assert body.get("meta") == "m"
        assert "Set-Cookie" in r.headers

class TestVerifyErrors(Base):
    @unittest_run_loop
    async def test_empty_sid_401(self):
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": ""})
        assert r.status == 401

    @unittest_run_loop
    async def test_bad_format_400(self):
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "abc 123"})
        assert r.status == 400

    @unittest_run_loop
    async def test_too_long_400(self):
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "a"*65})
        assert r.status == 400

    @unittest_run_loop
    async def test_unknown_sid_401(self):
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "nope"})
        assert r.status == 401

    @unittest_run_loop
    async def test_wrong_key_401_not_miss(self):
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": "x"*32}, cookies={"X-Session": "abc"})
        assert r.status == 401

    @unittest_run_loop
    async def test_expired_401(self):
        self.store.put("exp", "vasya", "", time.monotonic(), 0.01)
        time.sleep(0.02)
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "exp"})
        assert r.status == 401

    @unittest_run_loop
    async def test_ttl_limit_401(self):
        self.cfg.ttl_limit = 1
        self.store.put("ceil", "vasya", "", time.monotonic() - 2, 3600)
        r = await self.client.request("GET", "/verify", headers={"X-Api-Key": KEY}, cookies={"X-Session": "ceil"})
        assert r.status == 401
        assert self.store.get("ceil") is None

class TestForget(Base):
    @unittest_run_loop
    async def test_existing_204(self):
        self.store.put("abc-1234", "vasya", "", time.monotonic(), 3600)
        r = await self.client.request("GET", "/forget", headers={"X-Api-Key": KEY, "X-Session": "abc-1234"})
        assert r.status == 204
        assert self.store.get("abc-1234") is None

    @unittest_run_loop
    async def test_nonexistent_204(self):
        r = await self.client.request("GET", "/forget", headers={"X-Api-Key": KEY, "X-Session": "nope"})
        assert r.status == 204

    @unittest_run_loop
    async def test_empty_sid_400(self):
        r = await self.client.request("GET", "/forget", headers={"X-Api-Key": KEY, "X-Session": ""})
        assert r.status == 400

    @unittest_run_loop
    async def test_bad_format_400(self):
        r = await self.client.request("GET", "/forget", headers={"X-Api-Key": KEY, "X-Session": "abc 123"})
        assert r.status == 400

    @unittest_run_loop
    async def test_cookie_input(self):
        self.cfg.forget_input = "cookie"
        r = await self.client.request("GET", "/forget", headers={"X-Api-Key": KEY}, cookies={"X-Session": "abc-1234"})
        assert r.status == 204

    @unittest_run_loop
    async def test_query_string_input(self):
        self.cfg.forget_input = "query_string"
        r = await self.client.request("GET", "/forget?X-Session=abc-1234", headers={"X-Api-Key": KEY})
        assert r.status == 204

    @unittest_run_loop
    async def test_body_json_input(self):
        self.cfg.forget_input = "body_json"
        r = await self.client.request("GET", "/forget", headers={"X-Api-Key": KEY, "Content-Type": "application/json"},
                                     data=json.dumps({"X-Session": "abc-1234"}).encode())
        assert r.status == 204

class TestRouting(Base):
    @unittest_run_loop
    async def test_404_unknown_path(self):
        r = await self.client.request("GET", "/nope")
        assert r.status == 404

    @unittest_run_loop
    async def test_405_wrong_method(self):
        r = await self.client.request("POST", "/health")
        assert r.status == 405
