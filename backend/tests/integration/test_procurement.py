"""Integration tests for supplier quotations, POs, goods receipt, payments, and scorecards."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_procurement_po_receiving_payment_and_scorecard(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "proc-retail")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # Warehouse + Product
    wh = (
        await client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"code": "DC-01", "name": "Main DC", "warehouse_type": "distribution_center"},
        )
    ).json()
    prod = (
        await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={
                "sku_prefix": "KBD",
                "name": "Mechanical Keyboard",
                "variants": [
                    {
                        "sku": "KBD-TKL",
                        "name": "Tenkeyless Brown",
                        "cost_price": "45.00",
                        "unit_price": "110.00",
                    }
                ],
            },
        )
    ).json()
    v_id = prod["variants"][0]["id"]

    # Register Supplier + Quotation
    sup_resp = await client.post(
        "/api/v1/procurement/suppliers",
        headers=headers,
        json={
            "code": "SUP-KEY",
            "name": "KeyCraft Wholesale",
            "email": "orders@keycraft.io",
            "payment_terms_days": 30,
            "lead_time_days": 5,
        },
    )
    assert sup_resp.status_code == 201
    sup_id = sup_resp.json()["id"]

    q_resp = await client.post(
        "/api/v1/procurement/quotations",
        headers=headers,
        json={
            "supplier_id": sup_id,
            "variant_id": v_id,
            "quoted_unit_cost": "42.50",
            "min_order_qty": 20,
            "lead_time_days": 5,
        },
    )
    assert q_resp.status_code == 201

    # Create PO for 40 units @ $42.50 = $1700.00
    expected_date = (date.today() + timedelta(days=5)).isoformat()
    po_resp = await client.post(
        "/api/v1/procurement/purchase-orders",
        headers=headers,
        json={
            "supplier_id": sup_id,
            "warehouse_id": wh["id"],
            "expected_delivery_date": expected_date,
            "items": [{"variant_id": v_id, "quantity_ordered": 40, "unit_cost": "42.50"}],
        },
    )
    assert po_resp.status_code == 201
    po = po_resp.json()
    assert po["total_amount"] == "1700.00"
    po_item_id = po["items"][0]["id"]

    # Approve PO
    app_resp = await client.post(
        f"/api/v1/procurement/purchase-orders/{po['id']}/approve", headers=headers
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "ordered"

    # Receive all 40 units on time -> updates warehouse balance to 40
    grn_resp = await client.post(
        f"/api/v1/procurement/purchase-orders/{po['id']}/receive",
        headers=headers,
        json={
            "delivery_date": date.today().isoformat(),
            "items": [{"po_item_id": po_item_id, "quantity_received": 40, "batch_number": "KBD-1"}],
        },
    )
    assert grn_resp.status_code == 201

    bal = (
        await client.get(
            "/api/v1/inventory/balances", headers=headers, params={"warehouse_id": wh["id"]}
        )
    ).json()
    assert bal["items"][0]["quantity_on_hand"] == 40

    # Record partial payment ($1000)
    pmt_resp = await client.post(
        "/api/v1/procurement/payments",
        headers=headers,
        json={
            "supplier_id": sup_id,
            "po_id": po["id"],
            "amount": "1000.00",
            "payment_method": "ach",
            "reference_number": "ACH-771",
        },
    )
    assert pmt_resp.status_code == 201

    # Scorecard: 100% on-time, 100% fulfillment, $700 outstanding
    sc_resp = await client.get("/api/v1/procurement/suppliers/scorecards", headers=headers)
    assert sc_resp.status_code == 200
    sc = sc_resp.json()[0]
    assert sc["performance_score"] == "100.00"
    assert sc["outstanding_balance"] == "700.00"
