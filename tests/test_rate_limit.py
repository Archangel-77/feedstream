import pytest
from fastapi import Request
from httpx import ASGITransport, AsyncClient
from limits.storage import storage_from_string
from limits.strategies import FixedWindowRateLimiter

from feedstream.main import app, limiter


@pytest.mark.asyncio
async def test_rate_limit_exceeded_returns_429():
    @app.get("/__test_rate_limit")
    @limiter.limit("2/minute")
    async def _rate_limited_endpoint(request: Request) -> dict[str, bool]:
        return {"ok": True}

    previous_storage = limiter._storage
    previous_storage_uri = limiter._storage_uri
    previous_limiter = limiter._limiter
    previous_enabled = limiter.enabled

    in_memory_storage = storage_from_string("memory://")
    limiter._storage = in_memory_storage
    limiter._storage_uri = "memory://"
    limiter._limiter = FixedWindowRateLimiter(in_memory_storage)
    limiter.enabled = True

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/__test_rate_limit")).status_code == 200
            assert (await client.get("/__test_rate_limit")).status_code == 200
            third_response = await client.get("/__test_rate_limit")
            assert third_response.status_code == 429
            assert third_response.json()["detail"] == "Rate limit exceeded"
            assert "Retry-After" in third_response.headers
    finally:
        limiter._storage = previous_storage
        limiter._storage_uri = previous_storage_uri
        limiter._limiter = previous_limiter
        limiter.enabled = previous_enabled
        app.router.routes = [
            route for route in app.router.routes if route.path != "/__test_rate_limit"
        ]


def test_rate_limit_storage_uri_derived_from_settings():
    """Rate-limit storage must use the configured Redis URL, DB 1."""
    from feedstream.rate_limiter import _rate_limit_storage_uri

    assert _rate_limit_storage_uri("redis://localhost:6379/0") == "redis://localhost:6379/1"
    assert _rate_limit_storage_uri("redis://:secret@cache:6379/0") == "redis://:secret@cache:6379/1"


def test_rate_limit_configuration_values():
    from feedstream.rate_limiter import get_rate_limit

    assert get_rate_limit("ops") == "1000/hour"
    assert get_rate_limit("events") == "100/minute"
    assert get_rate_limit("unknown_tag") == "1000/hour"


@pytest.mark.asyncio
async def test_limits_fail_open_when_storage_is_unreachable():
    """A dead Redis must not turn rate-limited endpoints into 500s."""
    from fastapi import FastAPI, Request
    from slowapi import Limiter
    from slowapi.util import get_remote_address

    offline_limiter = Limiter(
        key_func=get_remote_address,
        storage_uri="redis://127.0.0.1:1/0",
        in_memory_fallback_enabled=True,
        swallow_errors=True,
    )
    test_app = FastAPI()

    @test_app.get("/ping")
    @offline_limiter.limit("1000/hour")
    async def ping(request: Request):
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.get("/ping")

    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_rate_limit_storage_defaults_to_redis_db_one():
    from feedstream import rate_limiter as rate_limiter_module

    assert rate_limiter_module._rate_limit_storage_uri("redis://host:6379/0") == (
        "redis://host:6379/1"
    )


def test_rate_limit_storage_can_be_overridden(monkeypatch):
    from feedstream import rate_limiter as rate_limiter_module

    monkeypatch.setattr(rate_limiter_module.settings, "rate_limit_storage_uri", "memory://")
    assert rate_limiter_module._rate_limit_storage_uri("redis://host:6379/0") == "memory://"
