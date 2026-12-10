"""Integration tests for Automation Engine rules/approvals and Enterprise expansion modules."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_automation_engine_and_enterprise_modules(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "auto-ent")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    br = (
        await client.post(
            "/api/v1/stores/branches",
            headers=headers,
            json={"code": "ENT-01", "name": "Enterprise Store"},
        )
    ).json()
    wh = (
        await client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"branch_id": br["id"], "code": "ENT-WH", "name": "Enterprise WH"},
        )
    ).json()
    prod = (
        await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={
                "sku_prefix": "GLV",
                "name": "Leather Gloves",
                "variants": [
                    {
                        "sku": "GLV-M",
                        "name": "Medium",
                        "cost_price": "15.00",
                        "unit_price": "40.00",
                        "reorder_point": 20,
                    }
                ],
            },
        )
    ).json()
    v_id = prod["variants"][0]["id"]

    # Receive 5 units (<= reorder_point 20 -> triggers low_stock alert)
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

    # Create two rules: one notification rule, one approval-gated PO draft rule
    r1 = await client.post(
        "/api/v1/automation/rules",
        headers=headers,
        json={
            "name": "Low Stock Alert",
            "trigger_type": "low_stock",
            "action_type": "notify",
            "requires_approval": False,
        },
    )
    assert r1.status_code == 201

    r2 = await client.post(
        "/api/v1/automation/rules",
        headers=headers,
        json={
            "name": "Auto Reorder Approval",
            "trigger_type": "low_stock",
            "action_type": "auto_draft_po",
            "requires_approval": True,
        },
    )
    assert r2.status_code == 201

    ev = await client.post("/api/v1/automation/evaluate", headers=headers)
    assert ev.status_code == 200
    assert ev.json()["rules_evaluated"] == 2
    assert ev.json()["notifications_created"] == 1
    assert ev.json()["approvals_created"] == 1

    # Approve the task
    approvals = (await client.get("/api/v1/automation/approvals", headers=headers)).json()
    task_id = approvals[0]["id"]
    dec = await client.post(
        f"/api/v1/automation/approvals/{task_id}/decision",
        headers=headers,
        params={"approve": True, "notes": "Approved for replenishment"},
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "approved"

    # Gift Card issue & redeem
    gc = (
        await client.post(
            "/api/v1/enterprise/gift-cards",
            headers=headers,
            json={"initial_balance": "100.00"},
        )
    ).json()
    redeem = await client.post(
        f"/api/v1/enterprise/gift-cards/{gc['card_code']}/redeem",
        headers=headers,
        json={"amount": "40.00"},
    )
    assert redeem.status_code == 200
    assert redeem.json()["current_balance"] == "60.00"

    # Store Audit, Franchise, Asset, Recall
    audit = await client.post(
        "/api/v1/enterprise/audits",
        headers=headers,
        json={"branch_id": br["id"], "score_pct": "96.50", "findings": ["Clean aisles"]},
    )
    assert audit.status_code == 201

    franchise = await client.post(
        "/api/v1/enterprise/franchises",
        headers=headers,
        json={
            "branch_id": br["id"],
            "franchisee_name": "Pacific Retail Partners",
            "territory": "Oregon",
        },
    )
    assert franchise.status_code == 201

    asset = await client.post(
        "/api/v1/enterprise/assets",
        headers=headers,
        json={"branch_id": br["id"], "asset_tag": "POS-09", "name": "Thermal Printer"},
    )
    assert asset.status_code == 201

    recall = await client.post(
        "/api/v1/enterprise/recalls",
        headers=headers,
        json={
            "variant_id": v_id,
            "batch_number": "B-99",
            "reason": "Dye transfer inspection",
            "affected_units": 5,
        },
    )
    assert recall.status_code == 201
