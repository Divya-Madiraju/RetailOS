"""Integration tests for multi-store regions, branches, staff assignments, and comparisons."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_multi_store_hierarchy_staff_and_comparison(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "metro-retail")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    admin_id = reg["user"]["id"]

    # Create Region
    region_resp = await client.post(
        "/api/v1/stores/regions",
        headers=headers,
        json={
            "code": "US-WEST",
            "name": "US West Coast",
            "country": "US",
            "monthly_target_revenue": "500000.00",
        },
    )
    assert region_resp.status_code == 201
    region_id = region_resp.json()["id"]

    # Create two branches
    b1 = await client.post(
        "/api/v1/stores/branches",
        headers=headers,
        json={
            "region_id": region_id,
            "code": "SFO-01",
            "name": "San Francisco Flagship",
            "store_type": "flagship",
            "city": "San Francisco",
            "state": "CA",
            "tax_rate_pct": "8.625",
            "floor_area_sqft": 5000,
        },
    )
    assert b1.status_code == 201
    b1_id = b1.json()["id"]

    b2 = await client.post(
        "/api/v1/stores/branches",
        headers=headers,
        json={
            "region_id": region_id,
            "code": "SEA-01",
            "name": "Seattle Downtown",
            "store_type": "standard",
            "city": "Seattle",
            "state": "WA",
            "tax_rate_pct": "10.250",
            "floor_area_sqft": 2000,
        },
    )
    assert b2.status_code == 201
    b2_id = b2.json()["id"]

    # Assign staff
    assign_resp = await client.post(
        f"/api/v1/stores/branches/{b1_id}/staff",
        headers=headers,
        json={"user_id": admin_id, "assignment_role": "store_director", "is_primary": True},
    )
    assert assign_resp.status_code == 201
    assert assign_resp.json()["is_primary"] is True

    # Record metrics for comparison
    m1 = await client.post(
        f"/api/v1/stores/branches/{b1_id}/metrics",
        headers=headers,
        json={
            "metric_date": "2026-12-09",
            "gross_revenue": "25000.00",
            "net_revenue": "23000.00",
            "transaction_count": 200,
            "units_sold": 540,
            "footfall_count": 800,
            "operating_cost": "7000.00",
        },
    )
    assert m1.status_code == 201

    m2 = await client.post(
        f"/api/v1/stores/branches/{b2_id}/metrics",
        headers=headers,
        json={
            "metric_date": "2026-12-09",
            "gross_revenue": "12000.00",
            "net_revenue": "11000.00",
            "transaction_count": 100,
            "units_sold": 220,
            "footfall_count": 250,
            "operating_cost": "3500.00",
        },
    )
    assert m2.status_code == 201

    comp_resp = await client.get("/api/v1/stores/branches/comparison", headers=headers)
    assert comp_resp.status_code == 200
    rows = comp_resp.json()
    assert len(rows) == 2
    assert rows[0]["branch_code"] == "SFO-01"
    assert rows[0]["avg_basket_value"] == "115.00"
    assert rows[1]["branch_code"] == "SEA-01"
    assert rows[1]["revenue_per_sqft"] == "5.50"
