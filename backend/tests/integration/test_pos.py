"""Integration tests for POS registers, sessions, checkout, split tender, hold, and refund."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_pos_full_register_checkout_hold_refund_and_close_flow(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "pos-retail")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # Create Branch + Warehouse + Register
    br_resp = await client.post(
        "/api/v1/stores/branches",
        headers=headers,
        json={"code": "NYC-01", "name": "Manhattan Store", "tax_rate_pct": "8.000"},
    )
    assert br_resp.status_code == 201
    branch_id = br_resp.json()["id"]

    wh_resp = await client.post(
        "/api/v1/inventory/warehouses",
        headers=headers,
        json={"branch_id": branch_id, "code": "NYC-WH", "name": "Manhattan Stockroom"},
    )
    assert wh_resp.status_code == 201
    wh_id = wh_resp.json()["id"]

    reg_resp = await client.post(
        "/api/v1/pos/registers",
        headers=headers,
        json={"branch_id": branch_id, "warehouse_id": wh_id, "code": "REG-01", "name": "Lane 1"},
    )
    assert reg_resp.status_code == 201
    register_id = reg_resp.json()["id"]

    # Create Product + Receive 10 units
    prod_resp = await client.post(
        "/api/v1/catalog/products",
        headers=headers,
        json={
            "sku_prefix": "HDPH",
            "name": "Studio Headphones",
            "base_tax_rate_pct": "10.000",
            "variants": [
                {
                    "sku": "HDPH-BLK",
                    "name": "Matte Black",
                    "cost_price": "40.00",
                    "unit_price": "100.00",
                }
            ],
        },
    )
    assert prod_resp.status_code == 201
    variant_id = prod_resp.json()["variants"][0]["id"]

    await client.post(
        "/api/v1/inventory/adjust",
        headers=headers,
        json={
            "warehouse_id": wh_id,
            "variant_id": variant_id,
            "quantity_delta": 10,
            "movement_type": "receive",
            "unit_cost": "40.00",
        },
    )

    # Open register shift with $200 float
    open_resp = await client.post(
        "/api/v1/pos/sessions/open",
        headers=headers,
        json={"register_id": register_id, "opening_float": "200.00"},
    )
    assert open_resp.status_code == 201
    session_id = open_resp.json()["id"]

    # Checkout 2 units ($200 + 10% tax = $220) with split cash ($150) + card ($100) => change $30
    order_resp = await client.post(
        "/api/v1/pos/orders",
        headers=headers,
        json={
            "register_session_id": session_id,
            "items": [{"variant_id": variant_id, "quantity": 2}],
            "payments": [
                {"method": "cash", "amount": "150.00"},
                {"method": "card", "amount": "100.00", "reference_code": "TXN-9988"},
            ],
        },
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    assert order["grand_total"] == "220.00"
    assert order["change_due"] == "30.00"
    assert len(order["receipt_signature"]) == 64
    order_item_id = order["items"][0]["id"]

    # Verify inventory deducted to 8
    bal_resp = await client.get(
        "/api/v1/inventory/balances", headers=headers, params={"warehouse_id": wh_id}
    )
    assert bal_resp.json()["items"][0]["quantity_on_hand"] == 8

    # Printable receipt
    rcp_resp = await client.get(f"/api/v1/pos/orders/{order['id']}/receipt", headers=headers)
    assert rcp_resp.status_code == 200
    assert rcp_resp.json()["totals"]["grand_total"] == "220.00"

    # Partial refund 1 unit ($110) in cash & restock
    ref_resp = await client.post(
        f"/api/v1/pos/orders/{order['id']}/refund",
        headers=headers,
        json={
            "refund_method": "cash",
            "reason": "Customer changed mind",
            "items": [{"order_item_id": order_item_id, "quantity": 1, "restock": True}],
        },
    )
    assert ref_resp.status_code == 200
    assert ref_resp.json()["status"] == "partially_refunded"

    # Verify inventory restored to 9
    bal_resp2 = await client.get(
        "/api/v1/inventory/balances", headers=headers, params={"warehouse_id": wh_id}
    )
    assert bal_resp2.json()["items"][0]["quantity_on_hand"] == 9

    # Hold cart and resume
    hold_resp = await client.post(
        "/api/v1/pos/orders",
        headers=headers,
        json={
            "register_session_id": session_id,
            "items": [{"variant_id": variant_id, "quantity": 1}],
            "hold_order": True,
        },
    )
    assert hold_resp.status_code == 201
    assert hold_resp.json()["status"] == "held"

    complete_held = await client.post(
        f"/api/v1/pos/orders/{hold_resp.json()['id']}/complete",
        headers=headers,
        json=[{"method": "upi", "amount": "110.00", "reference_code": "UPI-42"}],
    )
    assert complete_held.status_code == 200
    assert complete_held.json()["status"] == "completed"

    # Close register: expected cash = 200 (float) + 120 (net cash sale) - 110 (cash refund) = 210.00
    close_resp = await client.post(
        f"/api/v1/pos/sessions/{session_id}/close",
        headers=headers,
        json={"actual_counted_cash": "210.00", "closing_notes": "Balanced"},
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["expected_cash"] == "210.00"
    assert close_resp.json()["variance"] == "0.00"
