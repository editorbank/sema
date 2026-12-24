import os, pytest
from app.config import load_config, ConfigError

def test_ttl_default_above_limit(monkeypatch):
    monkeypatch.setenv("SEMA_API_KEY", "a" * 32)
    monkeypatch.setenv("SEMA_TTL_DEFAULT", "7200")
    monkeypatch.setenv("SEMA_TTL_LIMIT", "3600")
    with pytest.raises(SystemExit) as e:
        load_config()
    assert e.value.code == 2
