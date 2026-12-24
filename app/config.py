"""Чтение окружения, валидация, предупреждения (раздел 4 ТЗ)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

TRUTHY = {"1", "true", "yes", "on"}
FALSY = {"0", "false", "no", "off"}

BOOL_VARS = ("SEMA_COOKIE_SECURE",)
INT_VARS = (
    "SEMA_MEMORY_SIZE",
    "SEMA_META_MAX_LEN",
    "SEMA_PORT",
    "SEMA_SID_MAX_LEN",
    "SEMA_SUBJECT_MAX_LEN",
    "SEMA_TTL_DEFAULT",
    "SEMA_TTL_LIMIT",
)
NAME_VARS = ("SEMA_SUBJECT_NAME", "SEMA_META_NAME", "SEMA_SID_NAME")
RESERVED_NAMES = {"x-api-key", "x-remote-user", "x-session-meta", "expires_in", "session"}

METHODS = {"GET", "POST", "PUT", "DELETE", "PATCH"}
INPUTS = {"header", "cookie", "query_string", "body_json"}
CREATE_OUTPUTS = {"header", "cookie", "body_json"}
VERIFY_OUTPUTS = {"header", "body_json", "cookie_and_header", "cookie_and_body_json"}
FORGET_OUTPUTS = {"none", "cookie"}
LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

WORK_ENDPOINTS = ("create", "verify", "forget")


class ConfigError(Exception):
    """Фатальная ошибка конфигурации: процесс завершается с кодом 2."""


@dataclass(frozen=True)
class Config:
    api_key: str
    cookie_secure: bool
    method: dict            # kind -> метод или None (маршрут не зарегистрирован)
    path: dict              # kind -> путь или None
    input_kind: dict        # kind -> источник входных параметров
    output_kind: dict       # kind -> формат выходных параметров
    subject_name: str
    meta_name: str
    sid_name: str
    subject_max_len: int
    meta_max_len: int
    sid_max_len: int
    memory_size: int
    ttl_default: int
    ttl_limit: int
    port: int
    log_level: str
    health_path: str | None
    metrics_path: str | None
    warnings: tuple[str, ...] = ()


def _env(env: Mapping[str, str], name: str) -> str | None:
    value = env.get(name)
    if value is None or value == "":
        return None
    return value


def _parse_bool(env: Mapping[str, str], name: str) -> bool:
    raw = _env(env, name)
    if raw is None:
        return name == "SEMA_COOKIE_SECURE" and False
    low = raw.lower()
    if low in TRUTHY:
        return True
    if low in FALSY:
        return False
    raise ConfigError(f"{name}: ожидалось 1/true/yes/on или 0/false/no/off, получено {raw!r}")


def _parse_int(env: Mapping[str, str], name: str) -> int:
    raw = _env(env, name)
    if raw is None:
        return 0
    try:
        return int(raw)
    except ValueError:
        raise ConfigError(f"{name}: ожидалось десятичное целое, получено {raw!r}")


def load_config(env: Mapping[str, str] | None = None) -> Config:
    env = os.environ if env is None else env
    warnings: list[str] = []

    api_key = _env(env, "SEMA_API_KEY")
    if api_key is None:
        raise ConfigError("SEMA_API_KEY: переменная обязательна")
    if len(api_key) < 32:
        raise ConfigError("SEMA_API_KEY: длина менее 32 символов")

    cookie_secure = _parse_bool(env, "SEMA_COOKIE_SECURE")

    method: dict[str, str | None] = {}
    path: dict[str, str | None] = {}
    input_kind: dict[str, str] = {}
    output_kind: dict[str, str] = {}
    for kind in WORK_ENDPOINTS:
        upper = kind.upper()
        raw_method = env.get(f"SEMA_{upper}_METHOD")
        if raw_method is None:
            raw_method = "GET"
        if raw_method == "":
            method[kind] = None
        elif raw_method not in METHODS:
            raise ConfigError(
                f"SEMA_{upper}_METHOD: допустимо {'/'.join(sorted(METHODS))}, получено {raw_method!r}"
            )
        else:
            method[kind] = raw_method

        raw_path = env.get(f"SEMA_{upper}_PATH")
        if raw_path is None:
            raw_path = f"/{kind}"
        if raw_path == "":
            path[kind] = None
        elif not raw_path.startswith("/"):
            raise ConfigError(f"SEMA_{upper}_PATH: путь обязан начинаться с '/', получено {raw_path!r}")
        else:
            path[kind] = raw_path

        raw_input = env.get(f"SEMA_{upper}_INPUT")
        if raw_input is None:
            raw_input = {"create": "header", "verify": "cookie", "forget": "cookie"}[kind]
        if raw_input == "":
            input_kind[kind] = {"create": "header", "verify": "cookie", "forget": "cookie"}[kind]
        elif raw_input not in INPUTS:
            raise ConfigError(
                f"SEMA_{upper}_INPUT: допустимо {'/'.join(sorted(INPUTS))}, получено {raw_input!r}"
            )
        else:
            input_kind[kind] = raw_input

        raw_output = env.get(f"SEMA_{upper}_OUTPUT")
        if kind == "forget":
            allowed = FORGET_OUTPUTS
            default = "cookie"
        else:
            allowed = CREATE_OUTPUTS if kind == "create" else VERIFY_OUTPUTS
            default = "cookie" if kind == "create" else "header"
        if raw_output is None or raw_output == "":
            output_kind[kind] = default
        elif raw_output not in allowed:
            raise ConfigError(
                f"SEMA_{upper}_OUTPUT: допустимо {'/'.join(sorted(allowed))}, получено {raw_output!r}"
            )
        else:
            output_kind[kind] = raw_output

    active = [p for p in path.values() if p]
    if len(set(active)) != len(active):
        raise ConfigError("пути активных рабочих маршрутов совпадают")

    name_defaults = {"SEMA_SUBJECT_NAME": "subject", "SEMA_META_NAME": "meta", "SEMA_SID_NAME": "X-Session"}
    names: dict[str, str] = {}
    for var in NAME_VARS:
        raw = env.get(var)
        if raw is None:
            raw = name_defaults[var]
        if raw == "":
            raise ConfigError(f"{var}: имя параметра обязано быть непустым")
        if raw.lower() in RESERVED_NAMES:
            raise ConfigError(f"{var}: имя {raw!r} зарезервировано")
        names[var] = raw
    if len(set(names.values())) != len(names):
        raise ConfigError("SEMA_SUBJECT_NAME, SEMA_META_NAME и SEMA_SID_NAME обязаны быть различны")

    def _int_default(name: str, default: int) -> int:
        raw = env.get(name)
        if raw is None or raw == "":
            return default
        try:
            return int(raw)
        except ValueError:
            raise ConfigError(f"{name}: ожидалось десятичное целое, получено {raw!r}")

    subject_max_len = _int_default("SEMA_SUBJECT_MAX_LEN", 256)
    meta_max_len = _int_default("SEMA_META_MAX_LEN", 4096)
    sid_max_len = _int_default("SEMA_SID_MAX_LEN", 64)
    memory_size = _int_default("SEMA_MEMORY_SIZE", 10000)
    port = _int_default("SEMA_PORT", 8080)
    if subject_max_len <= 0:
        raise ConfigError("SEMA_SUBJECT_MAX_LEN: значение обязано быть больше 0")
    if meta_max_len <= 0:
        raise ConfigError("SEMA_META_MAX_LEN: значение обязано быть больше 0")
    if sid_max_len < 43:
        raise ConfigError(
            "SEMA_SID_MAX_LEN: значение обязано быть не менее 43 (длина secrets.token_urlsafe(32)); "
            "усечение sid не допускается"
        )
    if memory_size <= 0:
        raise ConfigError("SEMA_MEMORY_SIZE: значение обязано быть больше 0")
    if port <= 0:
        raise ConfigError("SEMA_PORT: значение обязано быть больше 0")

    ttl_default = _int_default("SEMA_TTL_DEFAULT", 3600)
    ttl_limit = _int_default("SEMA_TTL_LIMIT", 0)
    if ttl_default <= 0:
        raise ConfigError("SEMA_TTL_DEFAULT: значение обязано быть больше 0")
    if ttl_limit < 0:
        raise ConfigError("SEMA_TTL_LIMIT: отрицательное значение недопустимо")
    if ttl_limit > 0 and ttl_default > ttl_limit:
        raise ConfigError(
            f"SEMA_TTL_DEFAULT ({ttl_default}) больше SEMA_TTL_LIMIT ({ttl_limit}): ConfigError"
        )

    log_level = (env.get("SEMA_LOG_LEVEL") or "INFO").upper()
    if log_level not in LOG_LEVELS:
        raise ConfigError(
            f"SEMA_LOG_LEVEL: допустимо {'/'.join(sorted(LOG_LEVELS))}, получено {log_level!r}"
        )

    health_path = env.get("SEMA_HEALTH_PATH")
    if health_path is None:
        health_path = "/health"
    if health_path == "":
        health_path = None
    if health_path is not None and not health_path.startswith("/"):
        raise ConfigError("SEMA_HEALTH_PATH: путь обязан начинаться с '/'")

    metrics_path = env.get("SEMA_METRICS_PATH")
    if metrics_path is None:
        metrics_path = "/metrics"
    if metrics_path == "":
        metrics_path = None
    if metrics_path is not None and not metrics_path.startswith("/"):
        raise ConfigError("SEMA_METRICS_PATH: путь обязан начинаться с '/'")

    warnings.append("режим memory: один экземпляр, сессии не переживают рестарт процесса")
    if meta_max_len >= 8000 and ("header" in (input_kind["create"], input_kind["verify"])):
        warnings.append(
            f"SEMA_META_MAX_LEN={meta_max_len} при INPUT=header: строка заголовка "
            "может быть обрезана прокси (по умолчанию Nginx — 8 КБ на строку)"
        )

    return Config(
        api_key=api_key,
        cookie_secure=cookie_secure,
        method=method,
        path=path,
        input_kind=input_kind,
        output_kind=output_kind,
        subject_name=names["SEMA_SUBJECT_NAME"],
        meta_name=names["SEMA_META_NAME"],
        sid_name=names["SEMA_SID_NAME"],
        subject_max_len=subject_max_len,
        meta_max_len=meta_max_len,
        sid_max_len=sid_max_len,
        memory_size=memory_size,
        ttl_default=ttl_default,
        ttl_limit=ttl_limit,
        port=port,
        log_level=log_level,
        health_path=health_path,
        metrics_path=metrics_path,
        warnings=tuple(warnings),
    )
