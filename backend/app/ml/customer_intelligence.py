"""Customer intelligence: RFM K-Means segmentation, churn risk, CLV, and recommendations."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler


@dataclass
class CustomerScoreRecord:
    customer_id: str
    full_name: str
    recency_days: int
    frequency: int
    monetary: float
    segment_label: str
    churn_probability: float
    predicted_12m_clv: float


def score_customer_intelligence(records: list[dict]) -> list[CustomerScoreRecord]:
    """Segment customers with K-Means on RFM features and estimate churn + 12-month CLV."""
    if not records:
        return []

    rfm = np.array(
        [[r["recency_days"], r["frequency"], r["monetary"]] for r in records],
        dtype=float,
    )

    if len(records) >= 4:
        n_clusters = min(4, len(records))
        scaled = StandardScaler().fit_transform(rfm)
        km = KMeans(n_clusters=n_clusters, n_init=10, random_state=42)
        labels = km.fit_predict(scaled)
        # Rank clusters by average monetary minus recency penalty
        cluster_scores: dict[int, float] = {}
        for cid in range(n_clusters):
            mask = labels == cid
            cluster_scores[cid] = float(
                np.mean(rfm[mask, 2]) + np.mean(rfm[mask, 1]) * 25.0 - np.mean(rfm[mask, 0]) * 2.0
            )
        sorted_clusters = sorted(cluster_scores.items(), key=lambda x: x[1], reverse=True)
        ranked = [cid for cid, _ in sorted_clusters]
        tier_names = ["Champions", "Loyalists", "Potential", "At Risk"]
        cluster_name_map = {
            cid: tier_names[min(i, len(tier_names) - 1)] for i, cid in enumerate(ranked)
        }
    else:
        labels = np.zeros(len(records), dtype=int)
        cluster_name_map = {0: "Active"}

    results: list[CustomerScoreRecord] = []
    for idx, rec in enumerate(records):
        recency = max(0, int(rec["recency_days"]))
        freq = max(0, int(rec["frequency"]))
        monetary = max(0.0, float(rec["monetary"]))

        # Logistic churn probability calibrated on recency & repeat frequency
        z = -1.6 + 0.035 * recency - 0.35 * freq
        churn_prob = float(1.0 / (1.0 + np.exp(-z)))

        avg_order = monetary / freq if freq > 0 else monetary
        expected_annual_orders = max(0.5, freq * (1.0 - churn_prob) * 1.4)
        predicted_clv = round(avg_order * expected_annual_orders, 2)

        seg = (
            "At Risk"
            if churn_prob >= 0.65
            else cluster_name_map.get(int(labels[idx]), "Active")
        )
        results.append(
            CustomerScoreRecord(
                customer_id=rec["customer_id"],
                full_name=rec["full_name"],
                recency_days=recency,
                frequency=freq,
                monetary=round(monetary, 2),
                segment_label=seg,
                churn_probability=round(churn_prob, 3),
                predicted_12m_clv=predicted_clv,
            )
        )
    return sorted(results, key=lambda x: x.predicted_12m_clv, reverse=True)


def recommend_complementary_skus(
    baskets: list[list[str]],
    target_variant_id: str,
    top_k: int = 5,
) -> list[dict]:
    """Item-item cosine similarity collaborative filtering across historical order baskets."""
    if not baskets:
        return []

    target_count = 0
    co_counts: dict[str, int] = {}
    item_counts: dict[str, int] = {}

    for basket in baskets:
        unique_items = set(basket)
        for item in unique_items:
            item_counts[item] = item_counts.get(item, 0) + 1
        if target_variant_id in unique_items:
            target_count += 1
            for item in unique_items:
                if item != target_variant_id:
                    co_counts[item] = co_counts.get(item, 0) + 1

    if target_count == 0 or not co_counts:
        return []

    scored: list[dict] = []
    for other_id, co in co_counts.items():
        denom = float(np.sqrt(target_count * item_counts[other_id]))
        cosine_sim = co / denom if denom > 0 else 0.0
        confidence = co / target_count
        scored.append(
            {
                "variant_id": other_id,
                "co_occurrence_count": co,
                "similarity_score": round(cosine_sim, 4),
                "confidence": round(confidence, 4),
            }
        )
    return sorted(scored, key=lambda s: s["similarity_score"], reverse=True)[:top_k]
