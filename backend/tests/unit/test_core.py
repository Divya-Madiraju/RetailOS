"""Unit tests for RetailOS core security, cache, rate limiter, and health endpoints."""

from __future__ import annotations

import pyotp
import pytest

from app.core.cache import MemoryTTLCache
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import (
    compute_hmac_signature,
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_mfa_secret,
    get_mfa_provisioning_uri,
    hash_password,
    verify_mfa_code,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("RetailOS#2026!")
    assert hashed != "RetailOS#2026!"
    assert verify_password("RetailOS#2026!", hashed) is True
    assert verify_password("wrong-password", hashed) is False
    assert verify_password("", hashed) is False


def test_jwt_access_and_refresh_tokens() -> None:
    access = create_access_token("user-123", {"role": "store_manager"})
    refresh = create_refresh_token("user-123")

    access_payload = decode_token(access, expected_type="access")
    assert access_payload is not None
    assert access_payload["sub"] == "user-123"
    assert access_payload["role"] == "store_manager"

    assert decode_token(access, expected_type="refresh") is None
    refresh_payload = decode_token(refresh, expected_type="refresh")
    assert refresh_payload is not None
    assert refresh_payload["sub"] == "user-123"
    assert decode_token("not-a-valid-token") is None


def test_mfa_totp_and_hmac() -> None:
    secret = generate_mfa_secret()
    uri = get_mfa_provisioning_uri(secret, "cashier@retailos.local")
    assert "otpauth://totp/" in uri
    code = pyotp.TOTP(secret).now()
    assert verify_mfa_code(secret, code) is True
    assert verify_mfa_code(secret, "000000") is False or code == "000000"

    sig1 = compute_hmac_signature("order:1001:50.00", "secret-key")
    sig2 = compute_hmac_signature("order:1001:50.00", "secret-key")
    assert sig1 == sig2
    assert len(sig1) == 64


def test_sliding_window_rate_limiter() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=10)
    assert limiter.check("10.0.0.1", now=100.0) == (True, 2)
    assert limiter.check("10.0.0.1", now=101.0) == (True, 1)
    assert limiter.check("10.0.0.1", now=102.0) == (True, 0)
    assert limiter.check("10.0.0.1", now=103.0) == (False, 0)
    # Window slides past 100.0 at t=111.0
    assert limiter.check("10.0.0.1", now=111.0)[0] is True


@pytest.mark.asyncio
async def test_memory_ttl_cache() -> None:
    cache = MemoryTTLCache()
    await cache.set("kpi:daily", {"revenue": 12500.5}, ttl_seconds=60)
    assert await cache.get("kpi:daily") == {"revenue": 12500.5}
    await cache.delete("kpi:daily")
    assert await cache.get("kpi:daily") is None


@pytest.mark.asyncio
async def test_health_and_system_info_endpoints(client) -> None:
    health_resp = await client.get("/health")
    assert health_resp.status_code == 200
    body = health_resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "RetailOS"
    assert "X-Request-ID" in health_resp.headers

    ready_resp = await client.get("/ready")
    assert ready_resp.status_code == 200
    assert ready_resp.json()["status"] == "ready"

    info_resp = await client.get("/api/v1/system/info")
    assert info_resp.status_code == 200
    assert info_resp.json()["api_prefix"] == "/api/v1"
