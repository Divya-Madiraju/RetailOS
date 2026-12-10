"""Integration tests for omnichannel sales orders, returns approval, and anomaly flags."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_sales_order_lifecycle_and_suspicious_return_approval(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "sales-ret")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    br = (
        await client.post(
            "/api/v1/stores/branches",
            headers=headers,
            json={"code": "ORD-01", "name": "Online Fulfillment", "tax_rate_pct": "5.000"},
        )
    ).json()
    wh = (
        await client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"branch_id": br["id"], "code": "ORD-WH", "name": "Fulfillment WH"},
        )
    ).json()
    prod = (
        await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={
                "sku_prefix": "LAP",
                "name": "Pro Ultrabook",
                "variants": [
                    {
                        "sku": "LAP-14",
                        "name": "14-inch Silver",
                        "cost_price": "600.00",
                        "unit_price": "1000.00",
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
            "quantity_delta": 10,
            "movement_type": "receive",
        },
    )

    # Create Sales Order for 1 unit
    so_resp = await client.post(
        "/api/v1/sales/orders",
        headers=headers,
        json={
            "branch_id": br["id"],
            "warehouse_id": wh["id"],
            "channel": "online",
            "items": [{"variant_id": v_id, "quantity": 1}],
        },
    )
    assert so_resp.status_code == 201
    so = so_resp.json()
    assert so["grand_total"] == "1050.00"

    # Transition status to delivered
    st_resp = await client.patch(
        f"/api/v1/sales/orders/{so['id']}/status",
        headers=headers,
        json={"status": "delivered"},
    )
    assert st_resp.status_code == 200
    assert st_resp.json()["status"] == "delivered"

    # Salesperson performance
    perf = await client.get("/api/v1/sales/salesperson-performance", headers=headers)
    assert perf.status_code == 200
    assert perf.json()[0]["total_revenue"] == "1050.00"

    # Create suspicious return ($1000 defective claim on new_sealed item)
    ret_resp = await client.post(
        "/api/v1/sales/returns",
        headers=headers,
        json={
            "source_type": "sales_order",
            "source_order_id": so["id"],
            "branch_id": br["id"],
            "warehouse_id": wh["id"],
            "reason_category": "defective",
            "items": [
                {
                    "variant_id": v_id,
                    "quantity": 1,
                    "condition": "new_sealed",
                    "restockable": True,
                    "refund_unit_amount": "1000.00",
                }
            ],
        },
    )
    assert ret_resp.status_code == 201
    ret = ret_resp.json()
    assert ret["is_suspicious"] is True
    assert "high_value_return" in ret["suspicious_reason"]

    # Approve return -> restocks item back to 10
    dec_resp = await client.post(
        f"/api/v1/sales/returns/{ret['id']}/decision",
        headers=headers,
        params={"approve": True},
    )
    assert dec_resp.status_code == 200
    assert dec_resp.json()["status"] == "completed"

    bal = (
        await client.get(
            "/api/v1/inventory/balances", headers=headers, params={"warehouse_id": wh["id"]}
        )
    ).json()
    assert bal["items"][0]["quantity_on_hand"] == 10

    ret_analytics = await client.get("/api/v1/sales/returns/analytics", headers=headers)
    assert ret_analytics.status_code == 200
    assert ret_analytics.json()["suspicious_count"] == 1
