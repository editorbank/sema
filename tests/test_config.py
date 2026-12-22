import pytest

from app.config import ConfigError, load_config


def base(**o):
    env = {"SEMA_API_KEY": "k" * 32}
    env.update({k: str(v) for k, v in o.items()})
    return env


def test_defaults():
    cfg = load_config(base())
    assert cfg.create_path == "/create"
    assert cfg.verify_path == "/verify"
    assert cfg.forget_path == "/forget"
    assert cfg.health_path == "/health"
    assert cfg.metrics_path == "/metrics"
    assert cfg.create_method == "GET"
    assert cfg.verify_input == "cookie"
    assert cfg.create_output == "cookie"
    assert cfg.verify_output == "header"
    assert cfg.ttl_default == 3600
    assert cfg.ttl_limit == 0


def test_api_key_required():
    with pytest.raises(ConfigError):
        load_config({})


def test_api_key_min_len():
    with pytest.raises(ConfigError):
        load_config({"SEMA_API_KEY": "short"})


def test_bad_bool():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_COOKIE_SECURE="maybe"))


def test_bad_int():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_PORT="12x"))


def test_ttl_limit_less_than_default():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_TTL_DEFAULT="10", SEMA_TTL_LIMIT="5"))


def test_negative_ttl_limit():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_TTL_LIMIT="-1"))


def test_path_must_start_with_slash():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_CREATE_PATH="create"))


def test_duplicate_paths():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_CREATE_PATH="/x", SEMA_VERIFY_PATH="/x"))


def test_name_conflict():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_SUBJECT_NAME="X-Api-Key"))


def test_names_must_be_distinct():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_SUBJECT_NAME="a", SEMA_META_NAME="a"))


def test_empty_method_disables_route():
    cfg = load_config(base(SEMA_CREATE_METHOD=""))
    assert cfg.create_method == ""


def test_invalid_input_mode():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_CREATE_INPUT="xml"))


def test_invalid_output_mode():
    with pytest.raises(ConfigError):
        load_config(base(SEMA_CREATE_OUTPUT="nope"))
