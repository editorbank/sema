"""Валидация конфигурации (ТЗ 1.0, раздел 4)."""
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
    assert cfg.ttl_default == 300 and cfg.ttl_limit == 36000
    assert cfg.path["create"] == "/create" and cfg.method["verify"] == "GET"
    assert cfg.api_key_name == "X-Api-Key"
    assert cfg.subject_name == "X-User"
    assert cfg.meta_name == "X-Meta"
    assert cfg.sid_name == "X-Session"
    assert cfg.ttl_name == "X-Ttl"
    assert cfg.input_kind == {"create": "header", "verify": "cookie", "forget": "cookie"}
    assert cfg.output_kind == {"create": "cookie_and_header", "verify": "cookie_and_header", "forget": "cookie"}
    assert cfg.sid_max_len == 43 and cfg.subject_max_len == 256 and cfg.meta_max_len == 4096


def test_ttl_default_over_limit_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_TTL_DEFAULT="7200", SEMA_TTL_LIMIT="3600"))


def test_negative_ttl_limit_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_TTL_LIMIT="-5"))


def test_short_api_key_is_config_error():
    with pytest.raises(ConfigError):
        load_config({"SEMA_API_KEY": "short"})


def test_reserved_cookie_name_is_config_error():
    for name in ("Max-Age", "Secure", "HttpOnly", "SameSite", "Path", "Domain", "Expires"):
        with pytest.raises(ConfigError):
            load_config(base_env(SEMA_SID_NAME=name))


def test_non_reserved_old_name_is_allowed():
    assert load_config(base_env(SEMA_SID_NAME="expires_in")).sid_name == "expires_in"


def test_bad_path_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_CREATE_PATH="create"))


def test_duplicate_paths_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_CREATE_PATH="/s", SEMA_VERIFY_PATH="/s"))
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_HEALTH_PATH="/metrics"))


def test_same_path_different_methods_allowed():
    cfg = load_config(base_env(
        SEMA_CREATE_PATH="/session", SEMA_CREATE_METHOD="POST",
        SEMA_VERIFY_PATH="/session", SEMA_VERIFY_METHOD="PUT",
        SEMA_FORGET_PATH="/session", SEMA_FORGET_METHOD="DELETE",
    ))
    assert cfg.path["create"] == cfg.path["verify"] == cfg.path["forget"] == "/session"
    assert (cfg.method["create"], cfg.method["verify"], cfg.method["forget"]) == (
        "POST", "PUT", "DELETE",
    )


@pytest.mark.parametrize("over", [
    {"SEMA_CREATE_PATH": "/s", "SEMA_CREATE_METHOD": "POST",
     "SEMA_VERIFY_PATH": "/s", "SEMA_VERIFY_METHOD": "POST"},
    {"SEMA_CREATE_PATH": "/health", "SEMA_CREATE_METHOD": "GET"},
    {"SEMA_VERIFY_PATH": "/metrics", "SEMA_VERIFY_METHOD": "GET"},
])
def test_same_path_and_method_is_config_error(over):
    with pytest.raises(ConfigError):
        load_config(base_env(**over))


def test_same_path_as_service_with_different_method_allowed():
    cfg = load_config(base_env(SEMA_CREATE_PATH="/health", SEMA_CREATE_METHOD="POST"))
    assert cfg.method["create"] == "POST"


def test_bad_method_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_CREATE_METHOD="BREW"))


def test_empty_method_unregisters_route():
    cfg = load_config(base_env(SEMA_CREATE_METHOD=""))
    assert cfg.method["create"] is None


def test_bad_log_level_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_LOG_LEVEL="TRACE"))


@pytest.mark.parametrize("var", [
    "SEMA_TTL_DEFAULT", "SEMA_TTL_LIMIT", "SEMA_MEMORY_SIZE", "SEMA_PORT",
    "SEMA_SID_MAX_LEN", "SEMA_SUBJECT_MAX_LEN", "SEMA_META_MAX_LEN",
])
@pytest.mark.parametrize("val", ["", "1.5", "+10", "1_000", " 10", "abc"])
def test_bad_int_is_config_error(var, val):
    with pytest.raises(ConfigError):
        load_config(base_env(**{var: val}))


@pytest.mark.parametrize("var, val", [
    ("SEMA_SUBJECT_MAX_LEN", "0"),
    ("SEMA_META_MAX_LEN", "0"),
    ("SEMA_MEMORY_SIZE", "0"),
    ("SEMA_PORT", "0"),
    ("SEMA_TTL_DEFAULT", "0"),
    ("SEMA_TTL_LIMIT", "-1"),
    ("SEMA_SID_MAX_LEN", "42"),
])
def test_out_of_range_int_is_config_error(var, val):
    with pytest.raises(ConfigError):
        load_config(base_env(**{var: val}))


@pytest.mark.parametrize("val", ["1", "true", "YES", "on"])
def test_bool_truthy(val):
    assert load_config(base_env(SEMA_COOKIE_SECURE=val)).cookie_secure is True


@pytest.mark.parametrize("val", ["0", "false", "NO", "off"])
def test_bool_falsy(val):
    assert load_config(base_env(SEMA_COOKIE_SECURE=val)).cookie_secure is False


def test_bad_bool_is_config_error():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_COOKIE_SECURE="maybe"))


def test_name_vars_must_be_nonempty_and_distinct():
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_API_KEY_NAME=""))
    with pytest.raises(ConfigError):
        load_config(base_env(SEMA_TTL_NAME="X-User"))


def test_sid_max_len_43_is_allowed():
    cfg = load_config(base_env(SEMA_SID_MAX_LEN="43"))
    assert cfg.sid_max_len == 43


def test_forget_output_default_and_none():
    assert load_config(base_env()).output_kind["forget"] == "cookie"
    assert load_config(base_env(SEMA_FORGET_OUTPUT="none")).output_kind["forget"] == "none"


@pytest.mark.parametrize("var, val", [
    ("SEMA_CREATE_INPUT", "cookie"),
    ("SEMA_VERIFY_INPUT", "none"),
    ("SEMA_CREATE_OUTPUT", "none"),
    ("SEMA_VERIFY_OUTPUT", "cookie_and_cookie"),
    ("SEMA_FORGET_OUTPUT", "body_json"),
])
def test_bad_input_output_is_config_error(var, val):
    with pytest.raises(ConfigError):
        load_config(base_env(**{var: val}))


def test_empty_input_output_uses_default():
    cfg = load_config(base_env(
        SEMA_CREATE_INPUT="", SEMA_CREATE_OUTPUT="",
        SEMA_VERIFY_INPUT="", SEMA_VERIFY_OUTPUT="",
        SEMA_FORGET_INPUT="", SEMA_FORGET_OUTPUT="",
    ))
    assert cfg.input_kind["create"] == "header"
    assert cfg.output_kind["create"] == "cookie_and_header"
    assert cfg.output_kind["verify"] == "cookie_and_header"
    assert cfg.output_kind["forget"] == "cookie"


def test_warnings():
    cfg = load_config(base_env(SEMA_CREATE_INPUT="body_json"))
    assert any("body_json" in w and "GET" in w for w in cfg.warnings)
    assert len(cfg.warnings) == 2
