import json, time
from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase, unittest_run_loop

class DummyStorage:
    def __init__(self): self.d = {}
    def put(self, sid, subject, meta, ca, ttl): self.d[sid] = (subject, meta, ca, ca+ttl)
    def get(self, sid): return self.d.get(sid)
    def extend(self, sid, exp): return True
    def delete(self, sid): self.d.pop(sid, None)

class TestForget(AioHTTPTestCase):
    async def get_application(self):
        app = web.Application()
        app["config"] = type("C", (), {"api_key": "k"*32, "sid_name": "X-Session", "sid_max_len": 64, "forget_input": "header"})()
        app["storage"] = DummyStorage()
        from app.handlers.forget import handle
        app.router.add_get("/forget", handle)
        return app

    @unittest_run_loop
    async def test_forget_nonexistent_204(self):
        req = await self.client.request("GET", "/forget", headers={"X-Api-Key": "k"*32, "X-Session": "abc-1234"})
        assert req.status == 204
