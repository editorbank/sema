"""Общие помощники обработчиков: ключ, источники параметров, разбор тела, ошибки."""
from __future__ import annotations

import hmac
import json
from typing import Any

from aiohttp import web


def error_response(status: int, code: str) -> web.Response:
    return web.json_response({"error": code}, status=status)


def check_api_key(request: web.Request) -> bool:
    provided = request.headers.get("X-Api-Key")
    if provided is None:
        return False
    expected: str = request.app["cfg"].api_key
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def require_api_key(request: web.Request) -> web.Response | None:
    if not check_api_key(request):
        return error_response(401, "unauthorized")
    return None


async def read_body_json(request: web.Request) -> dict[str, Any]:
    """Тело — JSON с Content-Type application/json (или +json); пустое тело допустимо.

    Возвращает dict (пустой, если тела нет). Нарушение типа или невалидный JSON — 400.
    """
    if not request.can_read_body:
        return {}
    ctype = request.content_type
    if ctype != "application/json" and not ctype.endswith("+json"):
        raise web.HTTPBadRequest(
            text='{"error": "bad_request"}', content_type="application/json"
        )
    raw = await request.read()
    if raw == b"":
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise web.HTTPBadRequest(
            text='{"error": "bad_request"}', content_type="application/json"
        )
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(
            text='{"error": "bad_request"}', content_type="application/json"
        )
    return data


def source_value(source: str, request: web.Request, body: dict[str, Any] | None, name: str) -> Any | None:
    """Значение параметра name из выбранного источника. None — параметра нет."""
    if source == "header":
        return request.headers.get(name)
    if source == "cookie":
        return request.cookies.get(name)
    if source == "query_string":
        return request.query.get(name)
    if source == "body_json":
        if body is None:
            return None
        return body.get(name)
    return None
