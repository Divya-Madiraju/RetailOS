"""Cross-module end-to-end verification covering the entire RetailOS operational lifecycle."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_full_retailos_cross_module_lifecycle(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "e2e-retailos")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # 1. Multi-store & Warehouse & Register
    br = (
        await client.post(
            "/api/v1/stores/branches",
            headers=headers,
            json={"code": "HQ-01", "name": "HQ Flagship", "tax_rate_pct": "10.000"},
        )
    ).json()
    wh = (
        await client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"branch_id": br["id"], "code": "HQ-WH", "name": "HQ Stockroom"},
        )
    ).json()
    rg = (
        await client.post(
            "/api/v1/pos/registers",
            headers=headers,
            json={
                "branch_id": br["id"],
                "warehouse_id": wh["id"],
                "code": "POS-01",
                "name": "Main",
            },
        )
    ).json()

    # 2. Catalog + Supplier + PO + Goods Receipt
    prod = (
        await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={
                "sku_prefix": "E2E-BAG",
                "name": "Canvas Tote",
                "variants": [
                    {
                        "sku": "E2E-BAG-NVY",
                        "name": "Navy",
                        "cost_price": "15.00",
                        "unit_price": "40.00",
                        "reorder_point": 18,
                    }
                ],
            },
        )
    ).json()
    v_id = prod["variants"][0]["id"]

    sup = (
        await client.post(
            "/api/v1/procurement/suppliers",
            headers=headers,
            json={"code": "SUP-TOTE", "name": "Canvas Co"},
        )
    ).json()
    po = (
        await client.post(
            "/api/v1/procurement/purchase-orders",
            headers=headers,
            json={
                "supplier_id": sup["id"],
                "warehouse_id": wh["id"],
                "items": [{"variant_id": v_id, "quantity_ordered": 20, "unit_cost": "15.00"}],
            },
        )
    ).json()
    await client.post(f"/api/v1/procurement/purchase-orders/{po['id']}/approve", headers=headers)
    await client.post(
        f"/api/v1/procurement/purchase-orders/{po['id']}/receive",
        headers=headers,
        json={"items": [{"po_item_id": po["items"][0]["id"], "quantity_received": 20}]},
    )

    # 3. CRM Customer + POS Shift + Checkout (5 units -> drops stock to 15 <= reorder_point 18)
    cust = (
        await client.post(
            "/api/v1/crm/customers",
            headers=headers,
            json={"full_name": "E2E Buyer", "email": "buyer@e2e.local"},
        )
    ).json()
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
                "customer_id": cust["id"],
                "items": [{"variant_id": v_id, "quantity": 5}],
                "payments": [{"method": "card", "amount": "220.00"}],
            },
        )
    ).json()
    assert order["grand_total"] == "220.00"
    await client.post(
        f"/api/v1/crm/customers/{cust['id']}/sync-order/{order['id']}", headers=headers
    )

    # 4. Automation Rule detects low stock (15 <= 18)
    await client.post(
        "/api/v1/automation/rules",
        headers=headers,
        json={
            "name": "Replenish Canvas Tote",
            "trigger_type": "low_stock",
            "action_type": "notify",
            "requires_approval": False,
        },
    )
    eval_res = (await client.post("/api/v1/automation/evaluate", headers=headers)).json()
    assert eval_res["notifications_created"] == 1

    # 5. P&L + ML Customer Intelligence + BI Optimization
    pnl = (await client.get("/api/v1/finance/pnl", headers=headers)).json()
    assert pnl["net_revenue"] == "200.00"
    assert pnl["estimated_cogs"] == "75.00"
    assert pnl["gross_profit"] == "125.00"

    ci = (await client.get("/api/v1/intelligence/customers/intelligence", headers=headers)).json()
    assert len(ci) == 1
    assert ci[0]["monetary"] == 220.0

    opt = (await client.get("/api/v1/intelligence/inventory/optimization", headers=headers)).json()
    assert opt[0]["reorder_recommended"] is True
