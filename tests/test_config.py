"""Валидация конфигурации."""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from app.config import ConfigError, load_config

KEY = "x" * 32


def base_env(**over):
    env = {"SEMA_API_KEY": KEY}
    env.update(over)
    return env


def test_defaults():
    cfg = load_config(base_env())
    assert cfg.ttl_default == 3600 and cfg.ttl_limit == 0
    assert cfg.path["create"] == "/create" and cfg.method["verify"] == "GET"


def test_ttl_default_over_limit_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_TTL_DEFAULT="7200", SEMA_TTL_LIMIT="3600"))


def test_negative_ttl_limit_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_TTL_LIMIT="-5"))


def test_short_api_key_is_config_error():
    with pytest.raises(ConfigError):
        load_config({"SEMA_API_KEY": "short"})


def test_reserved_name_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_SID_NAME="expires_in"))


def test_bad_path_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_CREATE_PATH="create"))


def test_duplicate_paths_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_CREATE_PATH="/s", SEMA_VERIFY_PATH="/s"))


def test_bad_method_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_CREATE_METHOD="BREW"))


def test_empty_method_unregisters_route():
    cfg = load_config(base_env(SEMA_CREATE_METHOD=""))
    assert cfg.method["create"] is None


def test_sid_max_len_below_43_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_SID_MAX_LEN="42"))


def test_sid_max_len_43_is_allowed():
    cfg = load_config(base_env(SEMA_SID_MAX_LEN="43"))
    assert cfg.sid_max_len == 43


def test_forget_output_default_and_none():
    assert load_config(base_env()).output_kind["forget"] == "cookie"
    assert load_config(base_env(SEMA_FORGET_OUTPUT="none")).output_kind["forget"] == "none"


def test_bad_forget_output_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_FORGET_OUTPUT="body_json"))
