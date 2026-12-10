"""Integration tests for authentication, RBAC permissions, MFA, sessions, and audit logs."""

from __future__ import annotations

import pyotp
import pytest
from httpx import AsyncClient


async def register_sample_org(client: AsyncClient, slug: str = "acme-retail") -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Acme Retail Group",
            "organization_slug": slug,
            "default_currency": "USD",
            "timezone": "UTC",
            "admin_email": f"admin@{slug}.com",
            "admin_full_name": "Admin User",
            "admin_password": "StrongPassword#123",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_org_registration_login_refresh_and_logout(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "northstar")
    access_token = reg["access_token"]
    refresh_token = reg["refresh_token"]
    assert reg["user"]["role_name"] == "Organization Admin"
    assert "pos:operate" in reg["user"]["permissions"]

    # Duplicate slug rejected
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Northstar Two",
            "organization_slug": "northstar",
            "admin_email": "other@northstar.com",
            "admin_full_name": "Other",
            "admin_password": "StrongPassword#123",
        },
    )
    assert dup.status_code == 409

    # Login
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@northstar.com",
            "password": "StrongPassword#123",
            "organization_slug": "northstar",
        },
    )
    assert login_resp.status_code == 200

    # Refresh rotation
    ref_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert ref_resp.status_code == 200
    new_refresh = ref_resp.json()["refresh_token"]
    assert new_refresh != refresh_token

    # Reusing rotated refresh token fails
    reuse_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert reuse_resp.status_code == 401

    # Logout revokes active refresh token
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"refresh_token": new_refresh},
    )
    assert logout_resp.status_code == 204
    revoked_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert revoked_resp.status_code == 401


@pytest.mark.asyncio
async def test_mfa_setup_enable_and_enforcement(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "mfa-store")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    setup_resp = await client.post("/api/v1/auth/mfa/setup", headers=headers)
    assert setup_resp.status_code == 200
    secret = setup_resp.json()["secret"]

    code = pyotp.TOTP(secret).now()
    enable_resp = await client.post(
        "/api/v1/auth/mfa/enable",
        headers=headers,
        json={"code": code},
    )
    assert enable_resp.status_code == 200
    assert enable_resp.json()["mfa_enabled"] is True

    # Login without MFA code must fail
    no_code = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@mfa-store.com", "password": "StrongPassword#123"},
    )
    assert no_code.status_code == 401

    # Login with valid MFA code succeeds
    with_code = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@mfa-store.com",
            "password": "StrongPassword#123",
            "mfa_code": pyotp.TOTP(secret).now(),
        },
    )
    assert with_code.status_code == 200


@pytest.mark.asyncio
async def test_rbac_role_creation_staff_user_and_audit_trail(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "rbac-mart")
    admin_headers = {"Authorization": f"Bearer {reg['access_token']}"}

    roles_resp = await client.get("/api/v1/auth/roles", headers=admin_headers)
    assert roles_resp.status_code == 200
    roles = roles_resp.json()
    cashier_role = next(r for r in roles if r["name"] == "Cashier")

    # Create cashier user
    create_user_resp = await client.post(
        "/api/v1/auth/users",
        headers=admin_headers,
        json={
            "email": "cashier@rbac-mart.com",
            "full_name": "Sam Cashier",
            "password": "CashierPass#123",
            "role_id": cashier_role["id"],
        },
    )
    assert create_user_resp.status_code == 201

    # Login as cashier
    cashier_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "cashier@rbac-mart.com", "password": "CashierPass#123"},
    )
    assert cashier_login.status_code == 200
    cashier_headers = {"Authorization": f"Bearer {cashier_login.json()['access_token']}"}

    # Cashier cannot access admin:users endpoints
    forbidden_resp = await client.get("/api/v1/auth/users", headers=cashier_headers)
    assert forbidden_resp.status_code == 403

    # Admin can create custom role and inspect audit logs
    custom_role = await client.post(
        "/api/v1/auth/roles",
        headers=admin_headers,
        json={
            "name": "Regional Auditor",
            "description": "Read-only analytics and finance",
            "permission_codes": ["analytics:read", "finance:read"],
        },
    )
    assert custom_role.status_code == 201
    assert custom_role.json()["permissions"] == ["analytics:read", "finance:read"]

    audit_resp = await client.get("/api/v1/auth/audit-logs", headers=admin_headers)
    assert audit_resp.status_code == 200
    actions = [item["action"] for item in audit_resp.json()["items"]]
    assert "organization.registered" in actions
    assert "user.created" in actions
