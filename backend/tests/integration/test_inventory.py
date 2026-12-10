"""Integration tests for warehouses, stock movements, transfers, expiry alerts, and valuation."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_inventory_receive_transfer_reconcile_alerts_and_valuation(
    client: AsyncClient,
) -> None:
    reg = await register_sample_org(client, "inv-mart")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # Create two warehouses
    wh1_resp = await client.post(
        "/api/v1/inventory/warehouses",
        headers=headers,
        json={
            "code": "DC-MAIN",
            "name": "Central Distribution Center",
            "warehouse_type": "distribution_center",
        },
    )
    assert wh1_resp.status_code == 201
    wh1_id = wh1_resp.json()["id"]

    wh2_resp = await client.post(
        "/api/v1/inventory/warehouses",
        headers=headers,
        json={"code": "STR-01", "name": "Downtown Backroom", "warehouse_type": "store_backroom"},
    )
    assert wh2_resp.status_code == 201
    wh2_id = wh2_resp.json()["id"]

    # Create perishable product
    prod_resp = await client.post(
        "/api/v1/catalog/products",
        headers=headers,
        json={
            "sku_prefix": "MILK-OAT",
            "name": "Barista Oat Milk",
            "is_perishable": True,
            "track_expiry": True,
            "variants": [
                {
                    "sku": "MILK-OAT-1L",
                    "name": "1L Carton",
                    "cost_price": "2.00",
                    "unit_price": "4.50",
                    "reorder_point": 15,
                }
            ],
        },
    )
    assert prod_resp.status_code == 201
    v_id = prod_resp.json()["variants"][0]["id"]

    # Receive 30 units with batch expiry in 10 days
    soon_expiry = (date.today() + timedelta(days=10)).isoformat()
    adj1 = await client.post(
        "/api/v1/inventory/adjust",
        headers=headers,
        json={
            "warehouse_id": wh1_id,
            "variant_id": v_id,
            "quantity_delta": 30,
            "movement_type": "receive",
            "unit_cost": "2.00",
            "batch_number": "OAT-2026-A",
            "expiry_date": soon_expiry,
        },
    )
    assert adj1.status_code == 200
    assert adj1.json()["quantity_on_hand"] == 30

    # Transfer 20 units from DC-MAIN to STR-01
    trf_create = await client.post(
        "/api/v1/inventory/transfers",
        headers=headers,
        json={
            "from_warehouse_id": wh1_id,
            "to_warehouse_id": wh2_id,
            "items": [{"variant_id": v_id, "quantity_requested": 20}],
        },
    )
    assert trf_create.status_code == 201
    trf_id = trf_create.json()["id"]

    trf_disp = await client.post(f"/api/v1/inventory/transfers/{trf_id}/dispatch", headers=headers)
    assert trf_disp.status_code == 200
    assert trf_disp.json()["status"] == "in_transit"

    trf_recv = await client.post(f"/api/v1/inventory/transfers/{trf_id}/receive", headers=headers)
    assert trf_recv.status_code == 200
    assert trf_recv.json()["status"] == "received"

    # Reconcile STR-01 to 18 units (shrinkage of -2)
    rec_resp = await client.post(
        "/api/v1/inventory/reconciliations",
        headers=headers,
        json={
            "warehouse_id": wh2_id,
            "notes": "Weekly cycle count",
            "counts": [{"variant_id": v_id, "counted_quantity": 18}],
        },
    )
    assert rec_resp.status_code == 201
    assert rec_resp.json()["total_variance_units"] == -2

    # Alerts: DC-MAIN now has 10 <= 15 (low_stock) + expiring batch
    alerts_resp = await client.get("/api/v1/inventory/alerts", headers=headers)
    assert alerts_resp.status_code == 200
    alert_types = {a["alert_type"] for a in alerts_resp.json()}
    assert "low_stock" in alert_types
    assert "expiring_soon" in alert_types

    # Valuation across both warehouses: 10 + 18 = 28 units * $2.00 cost = $56.00
    val_resp = await client.get("/api/v1/inventory/valuation", headers=headers)
    assert val_resp.status_code == 200
    assert val_resp.json()["total_units"] == 28
    assert val_resp.json()["total_cost_value"] == "56.00"
    assert val_resp.json()["total_retail_value"] == "126.00"
