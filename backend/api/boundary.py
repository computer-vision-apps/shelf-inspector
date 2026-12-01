"""Browser trust checks for a service reachable only from this computer, and bounded JSON request parsing."""

import asyncio
import re
from secrets import token_urlsafe

from fastapi import Request
from pydantic import BaseModel, ValidationError
from starlette.requests import ClientDisconnect
from starlette.responses import Response

from backend.settings import ServiceConfig
from backend.store.store import StoreError

COOKIE = "cv03_shelf_owner"
HOST = re.compile(r"(?:localhost|127\.0\.0\.1)(?::[0-9]{1,5})?")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def allowed(request: Request, config: ServiceConfig | None = None) -> bool:
    """Same-origin requests only. Locally: a loopback Host and peer. In the demo: the configured public origin."""
    hosts = request.headers.getlist("host")
    origins = request.headers.getlist("origin")
    sites = request.headers.getlist("sec-fetch-site")
    same_site = not sites or sites in (["same-origin"], ["none"])
    if config is not None and config.demo:
        return bool(len(hosts) == 1 and hosts[0] == config.public_host
                    and (not origins or origins == [config.public_origin]) and same_site)
    return bool(
        len(hosts) == 1 and HOST.fullmatch(hosts[0])
        and (not origins or origins == [f"http://{hosts[0]}"])
        and same_site
        and (request.client is None or request.client.host in {"127.0.0.1", "::1"}),
    )


def visitor(request: Request) -> str:
    """The client address (behind the reverse proxy, uvicorn takes it from the trusted X-Forwarded-For)."""
    return request.client.host if request.client else "unknown"


def owner(request: Request, create: bool = False) -> str:
    matches = [value.strip() for raw in request.headers.getlist("cookie") for pair in raw.split(";")
               for key, sep, value in [pair.strip().partition("=")] if sep and key == COOKIE]
    if len(matches) > 1 or (matches and not TOKEN.fullmatch(matches[0])):
        raise StoreError("invalid-session", 400)
    if matches:
        return matches[0]
    if create:
        return token_urlsafe(32)
    raise StoreError("not-found", 404)


def set_owner(response: Response, token: str, secure: bool = False) -> None:
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=30 * 86400, secure=secure)


async def read_json[T: BaseModel](request: Request, model: type[T], limit: int) -> T:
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
    except TimeoutError as error:
        raise StoreError("upload-timeout", 408) from error
    except ClientDisconnect as error:
        raise StoreError("upload-interrupted", 400) from error
    try:
        return model.model_validate_json(data)
    except ValidationError as error:
        raise StoreError("invalid-request", 422) from error
