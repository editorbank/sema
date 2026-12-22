from __future__ import annotations

import hmac
import json
import re
from typing import Any, Mapping

from aiohttp import web

SID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def json_error(status: int, code: str) -> web.Response:
    return web.json_response({"error": code}, status=status)


def unauthorized() -> web.Response:
    return json_error(401, "unauthorized")


def bad_request() -> web.Response:
    return json_error(400, "bad_request")


def not_found() -> web.Response:
    return json_error(404, "not_found")


def method_not_allowed() -> web.Response:
    return json_error(405, "method_not_allowed")


def internal_error() -> web.Response:
    return json_error(500, "internal")


def check_api_key(request: web.Request, expected: str) -> bool:
    got = request.headers.get("X-Api-Key")
    if got is None:
        return False
    return hmac.compare_digest(got, expected)


def _maybe_json_body(request: web.Request, body: bytes) -> dict[str, Any] | None:
    # returns dict if parsed as object, else None on not-json-object cases handled by caller
    if not body:
        return {}
    ctype = request.content_type  # '' if missing
    # aiohttp parses content_type; for missing it may be 'application/octet-stream'
    raw = request.headers.get("Content-Type", "")
    if raw == "":
        # no content-type; treat as bad if non-empty? TZ: "Непустое тело с другим типом..." so missing type + non-empty => bad
        return None
    # accept application/json or */*+json
    if ctype == "application/json" or raw.lower().split(";")[0].strip().endswith("+json"):
        try:
            data = json.loads(body)
        except Exception:
            return None
        if not isinstance(data, dict):
            # JSON but not object - treat as bad request per strictness
            return None
        return data
    return None


async def read_input(request: web.Request, mode: str, names: list[str]) -> tuple[dict[str, str] | None, bool]:
    """Return (values, had_body_parse_error).

    values: dict name->string for found params (only strings); missing absent.
    On parse error returns (None, True).
    """
    values: dict[str, str] = {}

    if mode == "query_string":
        for n in names:
            if n in request.query:
                values[n] = request.query[n]
        return values, False

    if mode == "header":
        for n in names:
            if n in request.headers:
                values[n] = request.headers[n]
        return values, False

    if mode == "cookie":
        for n in names:
            if n in request.cookies:
                values[n] = request.cookies[n]
        return values, False

    if mode == "body_json":
        body = await request.read()
        if not body:
            # empty body allowed; also merge query? TZ said "Значения из тела перекрывают значения из строки запроса по ключам"
            # so start with query then overlay body
            for n in names:
                if n in request.query:
                    values[n] = request.query[n]
            return values, False
        raw_ct = request.headers.get("Content-Type", "")
        if raw_ct == "":
            return None, True
        ct = request.content_type
        low = raw_ct.lower().split(";")[0].strip()
        is_json = ct == "application/json" or low.endswith("+json")
        if not is_json:
            return None, True
        try:
            data = json.loads(body)
        except Exception:
            return None, True
        if not isinstance(data, dict):
            return None, True
        # merge: query first, body overrides
        for n in names:
            if n in request.query:
                values[n] = request.query[n]
        for n in names:
            if n in data:
                v = data[n]
                if isinstance(v, str):
                    values[n] = v
                else:
                    # non-string value -> treat as bad request
                    return None, True
        return values, False

    return None, True


def set_cookie(response: web.Response, name: str, value: str, max_age: int, secure: bool) -> None:
    response.set_cookie(
        name=name,
        value=value,
        max_age=max_age,
        httponly=True,
        samesite="Lax",
        path="/",
        secure=secure,
    )


def clear_cookie(response: web.Response, name: str, secure: bool) -> None:
    set_cookie(response, name, "", 0, secure)


def validate_sid_format(sid: str) -> bool:
    return bool(SID_RE.match(sid))
