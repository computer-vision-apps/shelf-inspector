"""Loopback browser trust and bounded JSON request parsing."""
import asyncio
import re
from secrets import token_urlsafe

from fastapi import Request
from pydantic import ValidationError
from starlette.requests import ClientDisconnect

from backend.store import StoreError

COOKIE = "cv03_shelf_owner"
HOST = re.compile(r"(?:localhost|127\.0\.0\.1)(?::[0-9]{1,5})?")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def allowed(request: Request):
    hosts = request.headers.getlist("host")
    origins = request.headers.getlist("origin")
    sites = request.headers.getlist("sec-fetch-site")
    return (
        len(hosts) == 1 and HOST.fullmatch(hosts[0])
        and (not origins or origins == [f"http://{hosts[0]}"])
        and (not sites or sites in (["same-origin"], ["none"]))
        and (request.client is None or request.client.host in {"127.0.0.1", "::1"})
    )


def owner(request, create=False):
    matches = [value.strip() for raw in request.headers.getlist("cookie") for pair in raw.split(";")
               for key, sep, value in [pair.strip().partition("=")] if sep and key == COOKIE]
    if len(matches) > 1 or (matches and not TOKEN.fullmatch(matches[0])):
        raise StoreError("invalid-session", 400)
    if matches:
        return matches[0]
    if create:
        return token_urlsafe(32)
    raise StoreError("not-found", 404)


def set_owner(response, token):
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=30 * 86400)


async def read_json(request, model, limit):
    if request.headers.get("content-type", "").split(";", 1)[0].strip() != "application/json":
        raise StoreError("invalid-content-type", 415)
    if request.headers.get("content-encoding", "identity") != "identity":
        raise StoreError("invalid-content-type", 415)
    data = bytearray()
    try:
        async with asyncio.timeout(12):
            async for chunk in request.stream():
                if len(chunk) > limit - len(data):
                    raise StoreError("request-too-large", 413)
                data.extend(chunk)
    except TimeoutError as exc:
        raise StoreError("upload-timeout", 408) from exc
    except ClientDisconnect as exc:
        raise StoreError("upload-interrupted", 400) from exc
    try:
        return model.model_validate_json(data)
    except ValidationError as exc:
        raise StoreError("invalid-request", 422) from exc
