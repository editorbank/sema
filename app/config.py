from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import List


class ConfigError(ValueError):
    pass


BOOL_TRUE = {"1", "true", "yes", "on"}
BOOL_FALSE = {"0", "false", "no", "off"}
LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
INPUT_MODES = {"header", "cookie", "query_string", "body_json"}
CREATE_OUTPUT_MODES = {"header", "cookie", "body_json"}
VERIFY_OUTPUT_MODES = {"header", "body_json", "cookie_and_header", "cookie_and_body_json"}
FORBIDDEN_NAMES = {"X-Api-Key", "X-Remote-User", "X-Session-Meta", "expires_in", "session"}


def _get(name: str, default: str) -> str:
    val = os.environ.get(name)
    return default if val is None else val


def _parse_bool(name: str, default: str) -> bool:
    raw = _get(name, default)
    low = raw.strip().lower()
    if low in BOOL_TRUE:
        return True
    if low in BOOL_FALSE:
        return False
    raise ConfigError(f"{name}: invalid boolean value {raw!r}")


def _parse_int(name: str, default: str) -> int:
    raw = _get(name, default).strip()
    if raw == "" or raw.lstrip("-").isdigit() is False:
        raise ConfigError(f"{name}: expected decimal integer, got {raw!r}")
    # disallow -0? decimal integer; -0 parses but is 0
    return int(raw, 10)


def _parse_path(name: str, default: str) -> str:
    raw = _get(name, default)
    if raw == "":
        return ""
    if not raw.startswith("/"):
        raise ConfigError(f"{name}: path must start with '/'")
    return raw


def _parse_method(name: str, default: str) -> str:
    raw = _get(name, default).strip().upper()
    return raw


def _parse_choice(name: str, default: str, allowed: set[str]) -> str:
    raw = _get(name, default).strip()
    if raw not in allowed:
        raise ConfigError(f"{name}: invalid value {raw!r}, allowed: {sorted(allowed)}")
    return raw


@dataclass
class Config:
    api_key: str
    cookie_secure: bool
    create_input: str
    create_method: str
    create_output: str
    create_path: str
    forget_input: str
    forget_method: str
    forget_path: str
    health_path: str
    log_level: str
    memory_size: int
    meta_max_len: int
    meta_name: str
    metrics_path: str
    port: int
    sid_max_len: int
    sid_name: str
    subject_max_len: int
    subject_name: str
    ttl_default: int
    ttl_limit: int
    verify_input: str
    verify_method: str
    verify_output: str
    verify_path: str
    warnings: List[str] = field(default_factory=list)


def load_config(environ: dict[str, str] | None = None) -> Config:
    # environ param for tests; defaults to os.environ
    old = None
    if environ is not None:
        old = os.environ
        os.environ = environ  # type: ignore[assignment]
    try:
        return _load()
    finally:
        if old is not None:
            os.environ = old


def _load() -> Config:
    warnings: List[str] = []
    api_key = _get("SEMA_API_KEY", "")
    cookie_secure = _parse_bool("SEMA_COOKIE_SECURE", "false")
    create_input = _parse_choice("SEMA_CREATE_INPUT", "header", INPUT_MODES)
    create_method = _parse_method("SEMA_CREATE_METHOD", "GET")
    create_output = _parse_choice("SEMA_CREATE_OUTPUT", "cookie", CREATE_OUTPUT_MODES)
    create_path = _parse_path("SEMA_CREATE_PATH", "/create")
    forget_input = _parse_choice("SEMA_FORGET_INPUT", "cookie", INPUT_MODES)
    forget_method = _parse_method("SEMA_FORGET_METHOD", "GET")
    forget_path = _parse_path("SEMA_FORGET_PATH", "/forget")
    health_path = _parse_path("SEMA_HEALTH_PATH", "/health")
    log_level = _get("SEMA_LOG_LEVEL", "INFO").strip().upper()
    memory_size = _parse_int("SEMA_MEMORY_SIZE", "10000")
    meta_max_len = _parse_int("SEMA_META_MAX_LEN", "4096")
    meta_name = _get("SEMA_META_NAME", "meta")
    metrics_path = _parse_path("SEMA_METRICS_PATH", "/metrics")
    port = _parse_int("SEMA_PORT", "8080")
    sid_max_len = _parse_int("SEMA_SID_MAX_LEN", "64")
    sid_name = _get("SEMA_SID_NAME", "X-Session")
    subject_max_len = _parse_int("SEMA_SUBJECT_MAX_LEN", "256")
    subject_name = _get("SEMA_SUBJECT_NAME", "subject")
    ttl_default = _parse_int("SEMA_TTL_DEFAULT", "3600")
    ttl_limit = _parse_int("SEMA_TTL_LIMIT", "0")
    verify_input = _parse_choice("SEMA_VERIFY_INPUT", "cookie", INPUT_MODES)
    verify_method = _parse_method("SEMA_VERIFY_METHOD", "GET")
    verify_output = _parse_choice("SEMA_VERIFY_OUTPUT", "header", VERIFY_OUTPUT_MODES)
    verify_path = _parse_path("SEMA_VERIFY_PATH", "/verify")

    if len(api_key) < 32:
        raise ConfigError("SEMA_API_KEY must be at least 32 characters")
    if log_level not in LOG_LEVELS:
        raise ConfigError(f"SEMA_LOG_LEVEL: invalid value {log_level!r}")
    if memory_size <= 0:
        raise ConfigError("SEMA_MEMORY_SIZE must be > 0")
    if meta_max_len <= 0:
        raise ConfigError("SEMA_META_MAX_LEN must be > 0")
    if subject_max_len <= 0:
        raise ConfigError("SEMA_SUBJECT_MAX_LEN must be > 0")
    if sid_max_len <= 0:
        raise ConfigError("SEMA_SID_MAX_LEN must be > 0")
    if port <= 0:
        raise ConfigError("SEMA_PORT must be > 0")
    if ttl_default <= 0:
        raise ConfigError("SEMA_TTL_DEFAULT must be > 0")
    if ttl_limit < 0:
        raise ConfigError("SEMA_TTL_LIMIT must be >= 0")
    if ttl_limit > 0 and ttl_default > ttl_limit:
        raise ConfigError("SEMA_TTL_DEFAULT must be <= SEMA_TTL_LIMIT when SEMA_TTL_LIMIT > 0")

    names = [subject_name, meta_name, sid_name]
    if any(n == "" for n in names):
        raise ConfigError("SEMA_SUBJECT_NAME/SEMA_META_NAME/SEMA_SID_NAME must be non-empty")
    if len(set(names)) != 3:
        raise ConfigError("SEMA_SUBJECT_NAME, SEMA_META_NAME, SEMA_SID_NAME must be distinct")
    for n in names:
        if n in FORBIDDEN_NAMES:
            raise ConfigError(f"parameter name {n!r} conflicts with reserved name")

    # active routes: method empty => not registered
    active = []
    for label, path, method in [
        ("create", create_path, create_method),
        ("verify", verify_path, verify_method),
        ("forget", forget_path, forget_method),
        ("health", health_path, "GET"),
        ("metrics", metrics_path, "GET"),
    ]:
        if path == "":
            continue
        if method == "":
            continue
        active.append((label, path))
    paths = [p for _, p in active]
    if len(paths) != len(set(paths)):
        raise ConfigError("active endpoint paths must be unique")

    warnings.append("storage mode is memory: single instance, sessions are not persisted and not shared")

    return Config(
        api_key=api_key,
        cookie_secure=cookie_secure,
        create_input=create_input,
        create_method=create_method,
        create_output=create_output,
        create_path=create_path,
        forget_input=forget_input,
        forget_method=forget_method,
        forget_path=forget_path,
        health_path=health_path,
        log_level=log_level,
        memory_size=memory_size,
        meta_max_len=meta_max_len,
        meta_name=meta_name,
        metrics_path=metrics_path,
        port=port,
        sid_max_len=sid_max_len,
        sid_name=sid_name,
        subject_max_len=subject_max_len,
        subject_name=subject_name,
        ttl_default=ttl_default,
        ttl_limit=ttl_limit,
        verify_input=verify_input,
        verify_method=verify_method,
        verify_output=verify_output,
        verify_path=verify_path,
        warnings=warnings,
    )
