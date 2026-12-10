"""Integration tests for invoices, expenses, ledger, daily settlement, and P&L report."""

from __future__ import annotations

from datetime import date

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_finance_invoices_expenses_settlement_and_pnl(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "fin-retail")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    br = (
        await client.post(
            "/api/v1/stores/branches",
            headers=headers,
            json={"code": "FIN-01", "name": "Finance Store", "tax_rate_pct": "10.000"},
        )
    ).json()
    wh = (
        await client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"branch_id": br["id"], "code": "FIN-WH", "name": "Finance WH"},
        )
    ).json()
    prod = (
        await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={
                "sku_prefix": "WATCH",
                "name": "Smart Watch",
                "variants": [
                    {
                        "sku": "WATCH-PRO",
                        "name": "Obsidian",
                        "cost_price": "120.00",
                        "unit_price": "300.00",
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

    # Create Sales Order for 2 units ($600 subtotal + $60 tax = $660, COGS = $240)
    await client.post(
        "/api/v1/sales/orders",
        headers=headers,
        json={
            "branch_id": br["id"],
            "warehouse_id": wh["id"],
            "channel": "b2b",
            "items": [{"variant_id": v_id, "quantity": 2}],
        },
    )

    # Create & pay invoice
    inv = await client.post(
        "/api/v1/finance/invoices",
        headers=headers,
        json={"branch_id": br["id"], "subtotal": "600.00", "tax_total": "60.00"},
    )
    assert inv.status_code == 201
    pay_inv = await client.post(
        f"/api/v1/finance/invoices/{inv.json()['id']}/payments",
        headers=headers,
        json={"amount": "660.00"},
    )
    assert pay_inv.status_code == 200
    assert pay_inv.json()["status"] == "paid"

    # Record $100 rent expense + $10 tax
    exp = await client.post(
        "/api/v1/finance/expenses",
        headers=headers,
        json={
            "branch_id": br["id"],
            "category": "rent",
            "vendor_name": "Metro Properties",
            "amount": "100.00",
            "tax_amount": "10.00",
            "expense_date": date.today().isoformat(),
        },
    )
    assert exp.status_code == 201

    # P&L: Net revenue 600, COGS 240, Gross profit 360, OpEx 100, Net income 260, Net tax 50
    pnl_resp = await client.get(
        "/api/v1/finance/pnl", headers=headers, params={"branch_id": br["id"]}
    )
    assert pnl_resp.status_code == 200
    pnl = pnl_resp.json()
    assert pnl["net_revenue"] == "600.00"
    assert pnl["estimated_cogs"] == "240.00"
    assert pnl["gross_profit"] == "360.00"
    assert pnl["net_operating_income"] == "260.00"
    assert pnl["net_tax_liability"] == "50.00"

    # Daily settlement
    settle_resp = await client.post(
        f"/api/v1/finance/settlements/{br['id']}", headers=headers
    )
    assert settle_resp.status_code == 200
    assert settle_resp.json()["expenses_total"] == "100.00"
