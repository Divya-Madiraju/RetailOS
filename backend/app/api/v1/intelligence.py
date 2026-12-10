"""BI Analytics, ML Forecasting, Customer Intelligence, Pricing, Fraud, and Export APIs."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics.bi_engine import (
    build_excel_report,
    build_transaction_fraud_inputs,
    compute_inventory_optimization,
    compute_product_performance,
    gather_daily_sales_series,
)
from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.ml.customer_intelligence import (
    recommend_complementary_skus,
    score_customer_intelligence,
)
from app.ml.forecasting import run_demand_forecast
from app.ml.pricing_and_fraud import detect_transaction_fraud, simulate_pricing_scenarios
from app.models.catalog import ProductVariant
from app.models.crm import Customer
from app.models.identity import User
from app.models.intelligence import (
    CompetitorPriceSnapshot,
    ForecastRun,
    FraudInvestigation,
    MarketingCampaign,
)
from app.models.pos import POSOrder
from app.schemas.intelligence import (
    CampaignCreate,
    CampaignRead,
    CompetitorPriceCreate,
    FraudInvestigationRead,
    FraudResolveRequest,
    PricingSimulationRequest,
)

router = APIRouter(prefix="/intelligence", tags=["analytics-and-ml"])


@router.get("/products/performance")
async def product_performance_endpoint(
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await compute_product_performance(db, current_user.organization_id)


@router.get("/inventory/optimization")
async def inventory_optimization_endpoint(
    lead_time_days: int = Query(default=7, ge=1, le=90),
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await compute_inventory_optimization(
        db, current_user.organization_id, lead_time_days=lead_time_days
    )


@router.post("/forecast/demand")
async def demand_forecast_endpoint(
    horizon_days: int = Query(default=14, ge=1, le=90),
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    series = await gather_daily_sales_series(db, current_user.organization_id)
    result = run_demand_forecast(series, horizon_days=horizon_days)

    run = ForecastRun(
        organization_id=current_user.organization_id,
        scope_type="organization",
        horizon_days=horizon_days,
        model_name=result.model_name,
        mae=Decimal(str(result.mae)),
        mape_pct=Decimal(str(result.mape_pct)),
        predictions=result.forecast_points,
    )
    db.add(run)
    await db.flush()
    return asdict(result)


@router.get("/customers/intelligence")
async def customer_intelligence_endpoint(
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    customers = list(
        (
            await db.execute(
                select(Customer).where(Customer.organization_id == current_user.organization_id)
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(UTC)
    payload = []
    for c in customers:
        if c.last_purchase_at:
            lp = c.last_purchase_at
            if lp.tzinfo is None:
                lp = lp.replace(tzinfo=UTC)
            recency = max(0, (now - lp).days)
        else:
            recency = 45
        payload.append(
            {
                "customer_id": c.id,
                "full_name": c.full_name,
                "recency_days": recency,
                "frequency": c.order_count,
                "monetary": float(c.lifetime_spend),
            }
        )
    scored = score_customer_intelligence(payload)
    return [asdict(s) for s in scored]


@router.get("/recommendations/{variant_id}")
async def recommend_skus_endpoint(
    variant_id: str,
    top_k: int = Query(default=5, ge=1, le=20),
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    orders = list(
        (
            await db.execute(
                select(POSOrder)
                .where(POSOrder.organization_id == current_user.organization_id)
                .options(selectinload(POSOrder.items))
            )
        )
        .scalars()
        .all()
    )
    baskets = [[it.variant_id for it in o.items] for o in orders if len(o.items) > 1]
    return recommend_complementary_skus(baskets, variant_id, top_k=top_k)


@router.post("/pricing/competitor-snapshots", status_code=status.HTTP_201_CREATED)
async def add_competitor_price(
    payload: CompetitorPriceCreate,
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    snap = CompetitorPriceSnapshot(
        organization_id=current_user.organization_id,
        variant_id=payload.variant_id,
        competitor_name=payload.competitor_name,
        competitor_price=payload.competitor_price,
        observed_date=payload.observed_date or date.today(),
    )
    db.add(snap)
    await db.flush()
    return {"id": snap.id, "competitor_price": str(snap.competitor_price)}


@router.post("/pricing/simulate")
async def pricing_simulation_endpoint(
    payload: PricingSimulationRequest,
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    variant = (
        await db.execute(
            select(ProductVariant).where(
                ProductVariant.id == payload.variant_id,
                ProductVariant.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not variant:
        raise NotFoundError("Product variant not found.")

    comp_rows = list(
        (
            await db.execute(
                select(CompetitorPriceSnapshot).where(
                    CompetitorPriceSnapshot.organization_id == current_user.organization_id,
                    CompetitorPriceSnapshot.variant_id == variant.id,
                )
            )
        )
        .scalars()
        .all()
    )
    comp_avg = (
        sum(float(c.competitor_price) for c in comp_rows) / len(comp_rows) if comp_rows else None
    )
    return simulate_pricing_scenarios(
        current_price=float(variant.unit_price),
        unit_cost=float(variant.cost_price),
        baseline_units=payload.baseline_units,
        elasticity=payload.elasticity,
        competitor_avg_price=comp_avg,
    )


@router.post("/fraud/scan", response_model=list[FraudInvestigationRead])
async def run_fraud_scan_endpoint(
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[FraudInvestigationRead]:
    txs = await build_transaction_fraud_inputs(db, current_user.organization_id)
    flagged = detect_transaction_fraud(txs)

    existing_ids = set(
        (
            await db.execute(
                select(FraudInvestigation.entity_id).where(
                    FraudInvestigation.organization_id == current_user.organization_id
                )
            )
        )
        .scalars()
        .all()
    )

    for item in flagged:
        if item["entity_id"] not in existing_ids:
            db.add(
                FraudInvestigation(
                    organization_id=current_user.organization_id,
                    entity_type=item["entity_type"],
                    entity_id=item["entity_id"],
                    risk_score=item["risk_score"],
                    severity=item["severity"],
                    explanation_factors=item["explanation_factors"],
                )
            )
    await db.flush()

    rows = list(
        (
            await db.execute(
                select(FraudInvestigation)
                .where(FraudInvestigation.organization_id == current_user.organization_id)
                .order_by(desc(FraudInvestigation.risk_score))
            )
        )
        .scalars()
        .all()
    )
    return [FraudInvestigationRead.model_validate(r) for r in rows]


@router.post("/fraud/{investigation_id}/resolve", response_model=FraudInvestigationRead)
async def resolve_fraud_endpoint(
    investigation_id: str,
    payload: FraudResolveRequest,
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> FraudInvestigationRead:
    inv = (
        await db.execute(
            select(FraudInvestigation).where(
                FraudInvestigation.id == investigation_id,
                FraudInvestigation.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not inv:
        raise NotFoundError("Fraud investigation not found.")
    inv.status = payload.status
    inv.resolution_notes = payload.resolution_notes
    inv.investigated_by_user_id = current_user.id
    await db.flush()
    return FraudInvestigationRead.model_validate(inv)


@router.post("/campaigns", response_model=CampaignRead, status_code=status.HTTP_201_CREATED)
async def create_campaign_endpoint(
    payload: CampaignCreate,
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> CampaignRead:
    data = payload.model_dump()
    if not data["start_date"]:
        data["start_date"] = date.today()
    if not data["end_date"]:
        data["end_date"] = date.today()
    camp = MarketingCampaign(organization_id=current_user.organization_id, **data)
    db.add(camp)
    await db.flush()
    roi = (
        float((camp.attributed_revenue - camp.budget) / camp.budget * 100)
        if camp.budget > 0
        else 0.0
    )
    res = CampaignRead.model_validate(camp)
    res.roi_pct = round(roi, 2)
    return res


@router.get("/campaigns", response_model=list[CampaignRead])
async def list_campaigns(
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[CampaignRead]:
    rows = list(
        (
            await db.execute(
                select(MarketingCampaign)
                .where(MarketingCampaign.organization_id == current_user.organization_id)
                .order_by(desc(MarketingCampaign.created_at))
            )
        )
        .scalars()
        .all()
    )
    out: list[CampaignRead] = []
    for c in rows:
        item = CampaignRead.model_validate(c)
        item.roi_pct = (
            round(float((c.attributed_revenue - c.budget) / c.budget * 100), 2)
            if c.budget > 0
            else 0.0
        )
        out.append(item)
    return out


@router.get("/reports/product-performance.xlsx")
async def export_product_performance_xlsx(
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    perf = await compute_product_performance(db, current_user.organization_id)
    headers = [
        "SKU",
        "Product",
        "ABC Class",
        "Units Sold",
        "Refunded Units",
        "Revenue",
        "COGS",
        "Gross Profit",
        "Gross Margin %",
    ]
    rows = [
        [
            r["sku"],
            r["product_name"],
            r["abc_class"],
            r["units_sold"],
            r["refunded_units"],
            r["revenue"],
            r["cogs"],
            r["gross_profit"],
            r["gross_margin_pct"],
        ]
        for r in perf
    ]
    xlsx_bytes = build_excel_report("ProductPerformance", headers, rows)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=product_performance.xlsx"},
    )
