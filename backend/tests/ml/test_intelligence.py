"""Unit and integration tests for ML forecasting, RFM segmentation, pricing, fraud, and BI."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest
from httpx import AsyncClient

from app.ml.customer_intelligence import (
    recommend_complementary_skus,
    score_customer_intelligence,
)
from app.ml.forecasting import run_demand_forecast
from app.ml.pricing_and_fraud import detect_transaction_fraud, simulate_pricing_scenarios
from tests.integration.test_auth_rbac import register_sample_org


def test_demand_forecast_gradient_boosting_seasonality() -> None:
    start = date(2026, 9, 1)
    series = []
    for i in range(45):
        d = start + timedelta(days=i)
        weekend_boost = 15.0 if d.weekday() >= 5 else 0.0
        val = 40.0 + 0.3 * i + weekend_boost + float(np.sin(i)) * 3.0
        series.append((d, val))

    result = run_demand_forecast(series, horizon_days=14)
    assert result.model_name == "gradient_boosting_regressor"
    assert len(result.forecast_points) == 14
    assert result.mae >= 0.0
    assert all(p["predicted"] >= 0.0 for p in result.forecast_points)


def test_customer_rfm_clustering_churn_and_recommendations() -> None:
    records = [
        {
            "customer_id": "c1",
            "full_name": "VIP Alice",
            "recency_days": 2,
            "frequency": 14,
            "monetary": 2400.0,
        },
        {
            "customer_id": "c2",
            "full_name": "Loyal Bob",
            "recency_days": 8,
            "frequency": 8,
            "monetary": 900.0,
        },
        {
            "customer_id": "c3",
            "full_name": "New Cara",
            "recency_days": 15,
            "frequency": 2,
            "monetary": 120.0,
        },
        {
            "customer_id": "c4",
            "full_name": "Dormant Dan",
            "recency_days": 120,
            "frequency": 1,
            "monetary": 45.0,
        },
    ]
    scored = score_customer_intelligence(records)
    assert len(scored) == 4
    by_id = {s.customer_id: s for s in scored}
    assert by_id["c4"].churn_probability > by_id["c1"].churn_probability
    assert by_id["c1"].predicted_12m_clv > by_id["c4"].predicted_12m_clv

    baskets = [
        ["sku-coffee", "sku-filter", "sku-mug"],
        ["sku-coffee", "sku-filter"],
        ["sku-coffee", "sku-milk"],
        ["sku-tea", "sku-mug"],
    ]
    recs = recommend_complementary_skus(baskets, "sku-coffee", top_k=2)
    assert recs[0]["variant_id"] == "sku-filter"
    assert recs[0]["similarity_score"] > 0.5


def test_pricing_simulation_and_explainable_fraud_detection() -> None:
    sim = simulate_pricing_scenarios(
        current_price=50.0,
        unit_cost=22.0,
        baseline_units=200.0,
        elasticity=-1.2,
        competitor_avg_price=49.0,
    )
    assert len(sim["scenarios"]) == 9
    assert sim["max_projected_profit"] > 0

    txs = [
        {
            "entity_id": f"ok-{i}",
            "reference_number": f"ORD-{i}",
            "grand_total": 45.0 + i,
            "discount_ratio": 0.05,
            "item_count": 2,
            "refund_ratio": 0.0,
            "duplicate_window_hit": False,
        }
        for i in range(10)
    ]
    txs.append(
        {
            "entity_id": "bad-1",
            "reference_number": "ORD-FRAUD",
            "grand_total": 1800.0,
            "discount_ratio": 0.50,
            "item_count": 1,
            "refund_ratio": 1.0,
            "duplicate_window_hit": True,
        }
    )
    flagged = detect_transaction_fraud(txs)
    assert len(flagged) >= 1
    assert flagged[0]["entity_id"] == "bad-1"
    assert flagged[0]["severity"] == "critical"
    assert len(flagged[0]["explanation_factors"]) >= 3


@pytest.mark.asyncio
async def test_intelligence_endpoints_and_xlsx_export(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "intel-retail")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    br = (
        await client.post(
            "/api/v1/stores/branches",
            headers=headers,
            json={"code": "INT-01", "name": "Intel Branch", "tax_rate_pct": "0.000"},
        )
    ).json()
    wh = (
        await client.post(
            "/api/v1/inventory/warehouses",
            headers=headers,
            json={"branch_id": br["id"], "code": "INT-WH", "name": "Intel WH"},
        )
    ).json()
    rg = (
        await client.post(
            "/api/v1/pos/registers",
            headers=headers,
            json={"branch_id": br["id"], "warehouse_id": wh["id"], "code": "INT-R1", "name": "R1"},
        )
    ).json()
    prod = (
        await client.post(
            "/api/v1/catalog/products",
            headers=headers,
            json={
                "sku_prefix": "ESP",
                "name": "Espresso Machine",
                "variants": [
                    {
                        "sku": "ESP-900",
                        "name": "Stainless",
                        "cost_price": "200.00",
                        "unit_price": "500.00",
                        "reorder_point": 5,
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
    sess = (
        await client.post(
            "/api/v1/pos/sessions/open",
            headers=headers,
            json={"register_id": rg["id"], "opening_float": "100.00"},
        )
    ).json()
    # Checkout with 50% discount ($250 off $500) -> triggers fraud rule
    await client.post(
        "/api/v1/pos/orders",
        headers=headers,
        json={
            "register_session_id": sess["id"],
            "items": [{"variant_id": v_id, "quantity": 1, "discount_amount": "250.00"}],
            "payments": [{"method": "card", "amount": "250.00"}],
        },
    )

    perf = await client.get("/api/v1/intelligence/products/performance", headers=headers)
    assert perf.status_code == 200
    assert perf.json()[0]["abc_class"] == "A"

    opt = await client.get("/api/v1/intelligence/inventory/optimization", headers=headers)
    assert opt.status_code == 200
    assert len(opt.json()) == 1

    fc = await client.post("/api/v1/intelligence/forecast/demand?horizon_days=7", headers=headers)
    assert fc.status_code == 200
    assert len(fc.json()["forecast_points"]) == 7

    sim = await client.post(
        "/api/v1/intelligence/pricing/simulate",
        headers=headers,
        json={"variant_id": v_id, "baseline_units": 50, "elasticity": -1.3},
    )
    assert sim.status_code == 200
    assert len(sim.json()["scenarios"]) == 9

    fraud = await client.post("/api/v1/intelligence/fraud/scan", headers=headers)
    assert fraud.status_code == 200
    assert len(fraud.json()) == 1
    assert fraud.json()[0]["risk_score"] >= 35

    camp = await client.post(
        "/api/v1/intelligence/campaigns",
        headers=headers,
        json={"name": "Winter Roast", "budget": "500.00", "attributed_revenue": "2000.00"},
    )
    assert camp.status_code == 201
    assert camp.json()["roi_pct"] == 300.0

    xlsx = await client.get(
        "/api/v1/intelligence/reports/product-performance.xlsx", headers=headers
    )
    assert xlsx.status_code == 200
    assert xlsx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
