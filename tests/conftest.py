import os
import sys
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import create_app
from app.config import load_config


def base_env(**overrides):
    env = {
        "SEMA_API_KEY": "k" * 32,
        # defaults from TZ
    }
    env.update({k: str(v) for k, v in overrides.items()})
    return env


@pytest.fixture
async def make_client():
    clients = []

    async def _make(**env_overrides):
        cfg = load_config(base_env(**env_overrides))
        app = create_app(cfg)
        server = TestServer(app)
        client = TestClient(server)
        await client.start_server()
        clients.append(client)
        return client

    yield _make

    for c in clients:
        await c.close()
