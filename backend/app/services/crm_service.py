"""Customer CRM, loyalty tiers, points ledger, feedback sentiment, and retention analytics."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.crm import Customer, CustomerFeedback, LoyaltyPointLedger, LoyaltyProgram
from app.models.pos import POSOrder
from app.schemas.crm import (
    CustomerAnalyticsSummary,
    CustomerCreate,
    CustomerFeedbackCreate,
    CustomerUpdate,
    LoyaltyPointsAdjustRequest,
    LoyaltyProgramUpsert,
)

POSITIVE_WORDS = {"great", "excellent", "fast", "friendly", "love", "clean", "helpful", "amazing"}
NEGATIVE_WORDS = {"bad", "slow", "rude", "broken", "damaged", "expensive", "late", "terrible"}


def classify_sentiment(rating: int, comment: str) -> str:
    tokens = set(comment.lower().split())
    pos_hits = len(tokens & POSITIVE_WORDS)
    neg_hits = len(tokens & NEGATIVE_WORDS)
    if rating >= 4 and neg_hits == 0:
        return "positive"
    if rating <= 2 or neg_hits > pos_hits:
        return "negative"
    if pos_hits > neg_hits:
        return "positive"
    return "neutral"


def resolve_loyalty_tier(lifetime_spend: Decimal, thresholds: dict[str, int]) -> str:
    sorted_tiers = sorted(thresholds.items(), key=lambda kv: kv[1], reverse=True)
    for tier_name, min_spend in sorted_tiers:
        if lifetime_spend >= Decimal(min_spend):
            return tier_name
    return "bronze"


async def create_customer(db: AsyncSession, org_id: str, payload: CustomerCreate) -> Customer:
    code = (payload.customer_code or f"CUST-{uuid4().hex[:8].upper()}").upper()
    dup = (
        await db.execute(
            select(Customer).where(
                Customer.organization_id == org_id,
                Customer.customer_code == code,
            )
        )
    ).scalar_one_or_none()
    if dup:
        raise ConflictError(f"Customer code '{code}' already exists.")

    cust = Customer(
        organization_id=org_id,
        customer_code=code,
        full_name=payload.full_name,
        email=payload.email.lower(),
        phone=payload.phone,
        preferences=payload.preferences,
    )
    db.add(cust)
    await db.flush()
    return cust


async def get_customer_or_404(db: AsyncSession, org_id: str, customer_id: str) -> Customer:
    cust = (
        await db.execute(
            select(Customer).where(
                Customer.id == customer_id,
                Customer.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not cust:
        raise NotFoundError("Customer not found.")
    return cust


async def update_customer(
    db: AsyncSession,
    org_id: str,
    customer_id: str,
    payload: CustomerUpdate,
) -> Customer:
    cust = await get_customer_or_404(db, org_id, customer_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(cust, field, value)
    await db.flush()
    return cust


async def upsert_loyalty_program(
    db: AsyncSession, org_id: str, payload: LoyaltyProgramUpsert
) -> LoyaltyProgram:
    prog = (
        await db.execute(select(LoyaltyProgram).where(LoyaltyProgram.organization_id == org_id))
    ).scalar_one_or_none()
    if prog:
        prog.name = payload.name
        prog.points_per_currency_unit = payload.points_per_currency_unit
        prog.currency_per_point_redeem = payload.currency_per_point_redeem
        prog.tier_thresholds = payload.tier_thresholds
    else:
        prog = LoyaltyProgram(organization_id=org_id, **payload.model_dump())
        db.add(prog)
    await db.flush()
    return prog


async def adjust_loyalty_points(
    db: AsyncSession,
    org_id: str,
    customer_id: str,
    payload: LoyaltyPointsAdjustRequest,
) -> LoyaltyPointLedger:
    cust = await get_customer_or_404(db, org_id, customer_id)
    new_bal = cust.loyalty_points_balance + payload.points_delta
    if new_bal < 0:
        raise ValidationError(
            f"Insufficient loyalty points: balance={cust.loyalty_points_balance}, "
            f"requested={abs(payload.points_delta)}"
        )
    cust.loyalty_points_balance = new_bal
    entry = LoyaltyPointLedger(
        organization_id=org_id,
        customer_id=cust.id,
        points_delta=payload.points_delta,
        balance_after=new_bal,
        transaction_type=payload.transaction_type,
        reference_id=payload.reference_id,
        notes=payload.notes,
    )
    db.add(entry)
    await db.flush()
    return entry


async def sync_customer_purchase_from_pos(
    db: AsyncSession,
    org_id: str,
    customer_id: str,
    order_id: str,
) -> Customer:
    """Update customer lifetime spend, order count, segment, tier, and award loyalty points."""
    cust = await get_customer_or_404(db, org_id, customer_id)
    order = (
        await db.execute(
            select(POSOrder).where(POSOrder.id == order_id, POSOrder.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not order:
        raise NotFoundError("POS order not found.")

    cust.lifetime_spend = (cust.lifetime_spend + order.grand_total).quantize(Decimal("0.01"))
    cust.order_count += 1
    cust.last_purchase_at = datetime.now(UTC)
    cust.segment_tag = (
        "vip" if cust.lifetime_spend >= Decimal("1000.00") else (
            "repeat" if cust.order_count >= 2 else "active"
        )
    )

    prog = (
        await db.execute(select(LoyaltyProgram).where(LoyaltyProgram.organization_id == org_id))
    ).scalar_one_or_none()
    rate = prog.points_per_currency_unit if prog else Decimal("1.00")
    thresholds = (
        prog.tier_thresholds
        if prog
        else {"bronze": 0, "silver": 500, "gold": 2000, "platinum": 5000}
    )
    cust.loyalty_tier = resolve_loyalty_tier(cust.lifetime_spend, thresholds)

    points_earned = int(order.grand_total * rate)
    if points_earned > 0:
        await adjust_loyalty_points(
            db,
            org_id,
            cust.id,
            LoyaltyPointsAdjustRequest(
                points_delta=points_earned,
                transaction_type="earn",
                reference_id=order.id,
                notes=f"Earned from order {order.order_number}",
            ),
        )
    await db.flush()
    return cust


async def add_customer_feedback(
    db: AsyncSession,
    org_id: str,
    customer_id: str,
    payload: CustomerFeedbackCreate,
) -> CustomerFeedback:
    await get_customer_or_404(db, org_id, customer_id)
    fb = CustomerFeedback(
        organization_id=org_id,
        customer_id=customer_id,
        branch_id=payload.branch_id,
        order_id=payload.order_id,
        rating=payload.rating,
        channel=payload.channel,
        category=payload.category,
        comment=payload.comment,
        sentiment_label=classify_sentiment(payload.rating, payload.comment),
    )
    db.add(fb)
    await db.flush()
    return fb


async def get_customer_purchase_history(
    db: AsyncSession, org_id: str, customer_id: str
) -> list[POSOrder]:
    await get_customer_or_404(db, org_id, customer_id)
    rows = list(
        (
            await db.execute(
                select(POSOrder)
                .where(POSOrder.organization_id == org_id, POSOrder.customer_id == customer_id)
                .order_by(desc(POSOrder.created_at))
            )
        )
        .scalars()
        .all()
    )
    return rows


async def compute_crm_summary(db: AsyncSession, org_id: str) -> CustomerAnalyticsSummary:
    customers = list(
        (await db.execute(select(Customer).where(Customer.organization_id == org_id)))
        .scalars()
        .all()
    )
    total = len(customers)
    if total == 0:
        return CustomerAnalyticsSummary(
            total_customers=0,
            repeat_customers=0,
            repeat_purchase_rate_pct=Decimal("0.00"),
            average_lifetime_value=Decimal("0.00"),
            tier_distribution={},
            segment_distribution={},
        )

    repeat_count = sum(1 for c in customers if c.order_count >= 2)
    total_spend = sum((c.lifetime_spend for c in customers), Decimal("0.00"))
    repeat_rate = (Decimal(repeat_count) / Decimal(total) * Decimal("100")).quantize(
        Decimal("0.01")
    )
    avg_clv = (total_spend / Decimal(total)).quantize(Decimal("0.01"))

    return CustomerAnalyticsSummary(
        total_customers=total,
        repeat_customers=repeat_count,
        repeat_purchase_rate_pct=repeat_rate,
        average_lifetime_value=avg_clv,
        tier_distribution=dict(Counter(c.loyalty_tier for c in customers)),
        segment_distribution=dict(Counter(c.segment_tag for c in customers)),
    )
