"""Загрузка и валидация конфигурации из переменных окружения (раздел 4 ТЗ 1.0)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

TRUTHY = frozenset({"1", "true", "yes", "on"})
FALSY = frozenset({"0", "false", "no", "off"})
BOOL_VARS = ("SEMA_COOKIE_SECURE",)
INT_VARS = (
    "SEMA_SUBJECT_MAX_LEN",
    "SEMA_META_MAX_LEN",
    "SEMA_SID_MAX_LEN",
    "SEMA_MEMORY_SIZE",
    "SEMA_PORT",
    "SEMA_TTL_DEFAULT",
    "SEMA_TTL_LIMIT",
)
NAME_VARS = (
    "SEMA_API_KEY_NAME",
    "SEMA_SUBJECT_NAME",
    "SEMA_META_NAME",
    "SEMA_SID_NAME",
    "SEMA_TTL_NAME",
)
NAME_DEFAULTS = {
    "SEMA_API_KEY_NAME": "X-Api-Key",
    "SEMA_SUBJECT_NAME": "X-User",
    "SEMA_META_NAME": "X-Meta",
    "SEMA_SID_NAME": "X-Session",
    "SEMA_TTL_NAME": "X-Ttl",
}
RESERVED_COOKIE_ATTRS = frozenset(
    {"max-age", "expires", "path", "domain", "secure", "httponly", "samesite"}
)
WORKING_ENDPOINTS = ("create", "verify", "forget")
ALL_ENDPOINTS = ("create", "verify", "forget", "health", "metrics")
ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "DELETE", "PATCH"})
ALLOWED_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
INPUT_DEFAULTS = {"create": "header", "verify": "cookie", "forget": "cookie"}
OUTPUT_DEFAULTS = {"create": "cookie_and_header", "verify": "cookie_and_header", "forget": "cookie"}
INPUTS = {
    "create": frozenset({"body_json", "query_string", "header"}),
    "verify": frozenset({"header", "cookie", "query_string", "body_json"}),
    "forget": frozenset({"body_json", "cookie", "query_string", "header"}),
}
OUTPUTS = {
    "create": frozenset({"body_json", "cookie", "cookie_and_body_json", "cookie_and_header", "header"}),
    "verify": frozenset({"header", "body_json", "cookie_and_header", "cookie_and_body_json", "cookie"}),
    "forget": frozenset({"cookie", "none"}),
}
INT_DEFAULTS = {
    "SEMA_SUBJECT_MAX_LEN": "256",
    "SEMA_META_MAX_LEN": "4096",
    "SEMA_SID_MAX_LEN": "43",
    "SEMA_MEMORY_SIZE": "10000",
    "SEMA_PORT": "8080",
    "SEMA_TTL_DEFAULT": "300",
    "SEMA_TTL_LIMIT": "36000",
}
PATH_DEFAULTS = {
    "create": "/create",
    "verify": "/verify",
    "forget": "/forget",
    "health": "/health",
    "metrics": "/metrics",
}
METHOD_DEFAULTS = {"create": "GET", "verify": "GET", "forget": "GET"}
_INT_RE = re.compile(r"-?[0-9]+")


class ConfigError(Exception):
    """Фатальная ошибка конфигурации: процесс завершается с кодом 2."""


@dataclass
class Config:
    api_key: str
    api_key_name: str
    subject_name: str
    meta_name: str
    sid_name: str
    ttl_name: str
    subject_max_len: int
    meta_max_len: int
    sid_max_len: int
    memory_size: int
    ttl_default: int
    ttl_limit: int
    port: int
    log_level: str
    cookie_secure: bool
    path: dict[str, str | None]
    method: dict[str, str | None]
    input_kind: dict[str, str]
    output_kind: dict[str, str]
    warnings: tuple[str, ...] = field(default_factory=tuple)


def load_config(env: dict[str, str] | None = None) -> Config:
    env = os.environ if env is None else env

    def raw(name: str, default: str = "") -> str:
        return env.get(name, default)

    def bool_var(name: str) -> bool:
        val = raw(name)
        if val == "":
            return False
        lower = val.lower()
        if lower in TRUTHY:
            return True
        if lower in FALSY:
            return False
        raise ConfigError(f"{name}: недопустимое логическое значение {val!r}")

    def int_var(name: str) -> int:
        val = raw(name, INT_DEFAULTS[name])
        if not _INT_RE.fullmatch(val):
            raise ConfigError(f"{name}: ожидается целое число вида -?[0-9]+, получено {val!r}")
        return int(val)

    api_key = raw("SEMA_API_KEY")
    if len(api_key) < 32:
        raise ConfigError("SEMA_API_KEY: длина должна быть не менее 32 символов")

    values = {name: raw(name, default) for name, default in NAME_DEFAULTS.items()}
    if any(not val for val in values.values()):
        raise ConfigError("SEMA_*_NAME: значения не должны быть пустыми")
    if len(set(values.values())) != len(values):
        raise ConfigError("SEMA_*_NAME: значения должны попарно различаться")
    if values["SEMA_SID_NAME"].lower() in RESERVED_COOKIE_ATTRS:
        raise ConfigError("SEMA_SID_NAME: имя не должно совпадать с атрибутом куки")

    ints = {name: int_var(name) for name in INT_VARS}
    if ints["SEMA_SUBJECT_MAX_LEN"] <= 0:
        raise ConfigError("SEMA_SUBJECT_MAX_LEN: должно быть больше 0")
    if ints["SEMA_META_MAX_LEN"] <= 0:
        raise ConfigError("SEMA_META_MAX_LEN: должно быть больше 0")
    if ints["SEMA_SID_MAX_LEN"] < 43:
        raise ConfigError("SEMA_SID_MAX_LEN: должно быть не менее 43")
    if ints["SEMA_MEMORY_SIZE"] <= 0:
        raise ConfigError("SEMA_MEMORY_SIZE: должно быть больше 0")
    if ints["SEMA_PORT"] <= 0:
        raise ConfigError("SEMA_PORT: должно быть больше 0")
    if ints["SEMA_TTL_DEFAULT"] <= 0:
        raise ConfigError("SEMA_TTL_DEFAULT: должно быть больше 0")
    if ints["SEMA_TTL_LIMIT"] < 0:
        raise ConfigError("SEMA_TTL_LIMIT: не может быть отрицательным")
    if ints["SEMA_TTL_LIMIT"] > 0 and ints["SEMA_TTL_DEFAULT"] > ints["SEMA_TTL_LIMIT"]:
        raise ConfigError("SEMA_TTL_DEFAULT: не может превышать SEMA_TTL_LIMIT")

    log_level = raw("SEMA_LOG_LEVEL", "INFO").upper()
    if log_level not in ALLOWED_LOG_LEVELS:
        raise ConfigError(f"SEMA_LOG_LEVEL: недопустимый уровень {raw('SEMA_LOG_LEVEL')!r}")

    cookies = {name: bool_var(name) for name in BOOL_VARS}

    path: dict[str, str | None] = {}
    for endpoint in ALL_ENDPOINTS:
        val = raw(f"SEMA_{endpoint.upper()}_PATH", PATH_DEFAULTS[endpoint])
        if val and not val.startswith("/"):
            raise ConfigError(f"SEMA_{endpoint.upper()}_PATH: путь должен начинаться с /")
        path[endpoint] = val or None

    method: dict[str, str | None] = {}
    for endpoint in WORKING_ENDPOINTS:
        val = raw(f"SEMA_{endpoint.upper()}_METHOD", METHOD_DEFAULTS[endpoint])
        if val == "":
            method[endpoint] = None
        elif val in ALLOWED_METHODS:
            method[endpoint] = val
        else:
            raise ConfigError(f"SEMA_{endpoint.upper()}_METHOD: недопустимый метод {val!r}")

    active_routes: set[tuple[str, str]] = set()
    for endpoint in ALL_ENDPOINTS:
        p = path[endpoint]
        if p is None:
            continue
        m = "GET" if endpoint in ("health", "metrics") else method[endpoint]
        if m is None:
            continue
        route = (m, p)
        if route in active_routes:
            raise ConfigError(f"SEMA_{endpoint.upper()}: маршрут {m} {p!r} уже используется")
        active_routes.add(route)

    input_kind: dict[str, str] = {}
    output_kind: dict[str, str] = {}
    for endpoint in WORKING_ENDPOINTS:
        in_val = raw(f"SEMA_{endpoint.upper()}_INPUT") or INPUT_DEFAULTS[endpoint]
        if in_val not in INPUTS[endpoint]:
            raise ConfigError(f"SEMA_{endpoint.upper()}_INPUT: недопустимое значение {in_val!r}")
        input_kind[endpoint] = in_val
        out_val = raw(f"SEMA_{endpoint.upper()}_OUTPUT") or OUTPUT_DEFAULTS[endpoint]
        if out_val not in OUTPUTS[endpoint]:
            raise ConfigError(f"SEMA_{endpoint.upper()}_OUTPUT: недопустимое значение {out_val!r}")
        output_kind[endpoint] = out_val

    warnings = [
        "режим memory с одним экземпляром: сессии не переживают рестарт и не разделяются между репликами"
    ]
    for endpoint in WORKING_ENDPOINTS:
        if input_kind[endpoint] == "body_json" and method[endpoint] == "GET":
            warnings.append(
                f"SEMA_{endpoint.upper()}_INPUT=body_json при SEMA_{endpoint.upper()}_METHOD=GET"
            )

    return Config(
        api_key=api_key,
        api_key_name=values["SEMA_API_KEY_NAME"],
        subject_name=values["SEMA_SUBJECT_NAME"],
        meta_name=values["SEMA_META_NAME"],
        sid_name=values["SEMA_SID_NAME"],
        ttl_name=values["SEMA_TTL_NAME"],
        subject_max_len=ints["SEMA_SUBJECT_MAX_LEN"],
        meta_max_len=ints["SEMA_META_MAX_LEN"],
        sid_max_len=ints["SEMA_SID_MAX_LEN"],
        memory_size=ints["SEMA_MEMORY_SIZE"],
        ttl_default=ints["SEMA_TTL_DEFAULT"],
        ttl_limit=ints["SEMA_TTL_LIMIT"],
        port=ints["SEMA_PORT"],
        log_level=log_level,
        cookie_secure=cookies["SEMA_COOKIE_SECURE"],
        path=path,
        method=method,
        input_kind=input_kind,
        output_kind=output_kind,
        warnings=tuple(warnings),
    )
