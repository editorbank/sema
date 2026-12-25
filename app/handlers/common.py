"""Общие вспомогательные функции для рабочих обработчиков (ТЗ 0.3)."""
from __future__ import annotations

import hmac
import json
import re

from aiohttp import web

from ..config import Config

SID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def check_api_key(request: web.Request) -> bool:
    cfg: Config = request.app["config"]
    provided = request.headers.get(cfg.api_key_name)
    if provided is None:
        return False
    return hmac.compare_digest(
        provided.encode("utf-8"), cfg.api_key.encode("utf-8")
    )


def require_api_key(request: web.Request) -> web.Response | None:
    if not check_api_key(request):
        return error_response(401, "unauthorized")
    return None


def error_response(status: int, code: str) -> web.Response:
    return web.json_response({"error": code}, status=status)


async def read_body_json(request: web.Request) -> dict | None:
    """Возвращает None при невалидном JSON, типе или Content-Type."""
    if not request.can_read_body:
        return {}
    ctype = request.content_type
    if ctype != "application/json" and not ctype.endswith("+json"):
        return None
    raw = await request.read()
    if not raw:
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def source_value(source: str, request: web.Request, body: dict | None, name: str):
    if source == "body_json":
        return body.get(name) if body is not None else None
    if source == "header":
        return request.headers.get(name)
    if source == "cookie":
        return request.cookies.get(name)
    return request.query.get(name)


def set_sid_cookie(resp: web.Response, cfg: Config, sid: str, max_age: int) -> None:
    value = f'"{sid}"' if sid == "" else sid
    parts = [
        f"{cfg.sid_name}={value}",
        f"Max-Age={max_age}",
        "HttpOnly",
        "SameSite=Lax",
        "Path=/",
    ]
    if cfg.cookie_secure:
        parts.append("Secure")
    resp.headers.add("Set-Cookie", "; ".join(parts))


def format_response(
    cfg: Config,
    output: str,
    *,
    sid: str,
    ttl: int,
    subject: str,
    meta: str,
) -> web.Response:
    use_cookie = output.startswith("cookie")
    use_headers = output in ("header", "cookie_and_header")
    use_body = output in ("body_json", "cookie_and_body_json")

    if use_body:
        data: dict = {}
        if output == "body_json":
            data[cfg.sid_name] = sid
            data[cfg.ttl_name] = ttl
        data[cfg.subject_name] = subject
        data[cfg.meta_name] = meta
        resp = web.json_response(data)
    else:
        resp = web.Response()

    if use_cookie:
        set_sid_cookie(resp, cfg, sid, ttl)

    if use_headers:
        if output == "header":
            resp.headers[cfg.sid_name] = sid
            resp.headers[cfg.ttl_name] = str(ttl)
        resp.headers[cfg.subject_name] = subject
        resp.headers[cfg.meta_name] = meta

    return resp
