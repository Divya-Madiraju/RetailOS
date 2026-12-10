"""Smart pricing elasticity simulation and explainable retail fraud detection."""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import IsolationForest


def simulate_pricing_scenarios(
    *,
    current_price: float,
    unit_cost: float,
    baseline_units: float,
    elasticity: float = -1.35,
    competitor_avg_price: float | None = None,
) -> dict:
    """Simulate revenue and gross profit across price deltas (-20% to +20%)."""
    deltas = [-0.20, -0.15, -0.10, -0.05, 0.0, 0.05, 0.10, 0.15, 0.20]
    scenarios: list[dict] = []
    best_profit = -1e18
    recommended_price = current_price

    for pct in deltas:
        new_price = max(unit_cost * 1.02, current_price * (1.0 + pct))
        price_ratio = new_price / current_price if current_price > 0 else 1.0
        # Constant-elasticity demand curve: Q_new = Q_0 * (P_new / P_0) ^ elasticity
        sim_units = max(0.0, baseline_units * (price_ratio**elasticity))
        if competitor_avg_price and new_price > competitor_avg_price * 1.15:
            sim_units *= 0.85
        sim_revenue = sim_units * new_price
        sim_profit = sim_units * (new_price - unit_cost)
        if sim_profit > best_profit:
            best_profit = sim_profit
            recommended_price = new_price
        scenarios.append(
            {
                "price_change_pct": round(pct * 100, 1),
                "simulated_price": round(new_price, 2),
                "projected_units": round(sim_units, 1),
                "projected_revenue": round(sim_revenue, 2),
                "projected_profit": round(sim_profit, 2),
            }
        )

    return {
        "current_price": round(current_price, 2),
        "unit_cost": round(unit_cost, 2),
        "competitor_avg_price": round(competitor_avg_price, 2) if competitor_avg_price else None,
        "recommended_price": round(recommended_price, 2),
        "max_projected_profit": round(best_profit, 2),
        "scenarios": scenarios,
    }


def detect_transaction_fraud(transactions: list[dict]) -> list[dict]:
    """Score POS/sales transactions using deterministic retail rules + IsolationForest."""
    if not transactions:
        return []

    features = np.array(
        [
            [
                float(t["grand_total"]),
                float(t["discount_ratio"]),
                float(t["item_count"]),
                float(t["refund_ratio"]),
            ]
            for t in transactions
        ],
        dtype=float,
    )

    iso_anomalies: set[int] = set()
    if len(transactions) >= 8:
        iso = IsolationForest(contamination=0.15, random_state=42)
        preds = iso.fit_predict(features)
        iso_anomalies = {idx for idx, pred in enumerate(preds) if pred == -1}

    flagged: list[dict] = []
    for idx, t in enumerate(transactions):
        factors: list[str] = []
        score = 0

        if t["discount_ratio"] >= 0.35:
            score += 40
            factors.append(f"High discount ratio ({t['discount_ratio']*100:.1f}%)")
        if t["refund_ratio"] >= 0.80 and t["grand_total"] >= 200.0:
            score += 35
            factors.append("High-value full or near-full refund")
        if t["grand_total"] >= 1500.0:
            score += 20
            factors.append(f"Outlier ticket size (${t['grand_total']:.2f})")
        if t.get("duplicate_window_hit"):
            score += 35
            factors.append("Duplicate amount within 60-second cashier window")
        if idx in iso_anomalies:
            score += 25
            factors.append("IsolationForest multivariate anomaly")

        risk_score = min(100, score)
        if risk_score >= 35:
            severity = (
                "critical"
                if risk_score >= 75
                else ("high" if risk_score >= 55 else "medium")
            )
            flagged.append(
                {
                    "entity_type": t.get("entity_type", "pos_order"),
                    "entity_id": t["entity_id"],
                    "reference_number": t["reference_number"],
                    "risk_score": risk_score,
                    "severity": severity,
                    "explanation_factors": factors,
                }
            )
    return sorted(flagged, key=lambda f: f["risk_score"], reverse=True)
