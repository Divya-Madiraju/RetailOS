"""Integration tests for CRM customer profiles, loyalty points, tiers, feedback, and CLV."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_crm_customer_loyalty_pos_sync_and_feedback(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "crm-retail")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # Configure loyalty program (2 points per $1)
    prog = await client.put(
        "/api/v1/crm/loyalty-program",
        headers=headers,
        json={
            "name": "RetailOS Rewards",
            "points_per_currency_unit": "2.00",
            "currency_per_point_redeem": "0.0100",
            "tier_thresholds": {"bronze": 0, "silver": 300, "gold": 1000, "platinum": 3000},
        },
    )
    assert prog.status_code == 200

    # Register customer
    cust_resp = await client.post(
        "/api/v1/crm/customers",
        headers=headers,
        json={
            "full_name": "Elena Rostova",
            "email": "elena@example.com",
            "phone": "+1-555-0199",
            "preferences": {"channel": "email", "category": "electronics"},
        },
    )
    assert cust_resp.status_code == 201
    cust_id = cust_resp.json()["id"]

    # Create branch, warehouse, register, product, stock, POS order for $500
    br = (
        await client.post(
            "/api/v1/stores/branches",
            headers=headers,
            json={"code": "CRM-01", "name": "Flagship", "tax_rate_pct": "0.000"},
        )
    ).json()
    wh = (
        await client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"branch_id": br["id"], "code": "CRM-WH", "name": "Flagship WH"},
        )
    ).json()
    rg = (
        await client.post(
            "/api/v1/pos/registers",
            headers=headers,
            json={"branch_id": br["id"], "warehouse_id": wh["id"], "code": "CRM-REG", "name": "R1"},
        )
    ).json()
    prod = (
        await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={
                "sku_prefix": "MON",
                "name": "4K Monitor",
                "variants": [
                    {
                        "sku": "MON-27",
                        "name": "27-inch",
                        "cost_price": "250.00",
                        "unit_price": "500.00",
                    }
                ],
            },
        )
    ).json()
    v_id = prod["variants"][0]["id"]
    await client.post(
        "/api/v1/inventory/adjust",
        headers=headers,
        json={
            "warehouse_id": wh["id"],
            "variant_id": v_id,
            "quantity_delta": 5,
            "movement_type": "receive",
        },
    )
    sess = (
        await client.post(
            "/api/v1/pos/sessions/open",
            headers=headers,
            json={"register_id": rg["id"], "opening_float": "100.00"},
        )
    ).json()
    order = (
        await client.post(
            "/api/v1/pos/orders",
            headers=headers,
            json={
                "register_session_id": sess["id"],
                "customer_id": cust_id,
                "items": [{"variant_id": v_id, "quantity": 1}],
                "payments": [{"method": "card", "amount": "500.00"}],
            },
        )
    ).json()

    # Sync POS order to customer CRM -> earns 1000 points and upgrades to silver tier
    sync_resp = await client.post(
        f"/api/v1/crm/customers/{cust_id}/sync-order/{order['id']}", headers=headers
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["loyalty_points_balance"] == 1000
    assert sync_resp.json()["loyalty_tier"] == "silver"

    # Redeem 200 points
    redeem_resp = await client.post(
        f"/api/v1/crm/customers/{cust_id}/points",
        headers=headers,
        json={"points_delta": -200, "transaction_type": "redeem", "notes": "Coupon"},
    )
    assert redeem_resp.status_code == 201
    assert redeem_resp.json()["balance_after"] == 800

    # Add feedback & verify sentiment tagging
    fb_resp = await client.post(
        f"/api/v1/crm/customers/{cust_id}/feedback",
        headers=headers,
        json={"rating": 5, "comment": "Great service and fast checkout!"},
    )
    assert fb_resp.status_code == 201
    assert fb_resp.json()["sentiment_label"] == "positive"

    summary = await client.get("/api/v1/crm/customers/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total_customers"] == 1
    assert summary.json()["average_lifetime_value"] == "500.00"
