"""Sales orders, status workflows, return approvals, suspicious return detection, and reports."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError, ValidationError
from app.models.catalog import Product, ProductVariant
from app.models.sales import ReturnRequest, ReturnRequestItem, SalesOrder, SalesOrderItem
from app.schemas.sales import (
    ReturnAnalyticsSummary,
    ReturnRequestCreate,
    SalesOrderCreate,
    SalesOrderStatusUpdate,
    SalespersonPerformanceRow,
)
from app.services.auth_service import record_audit_log
from app.services.inventory_service import apply_stock_movement, get_warehouse_or_404
from app.services.store_service import get_branch_or_404


async def create_sales_order(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: SalesOrderCreate,
) -> SalesOrder:
    branch = await get_branch_or_404(db, org_id, payload.branch_id)
    await get_warehouse_or_404(db, org_id, payload.warehouse_id)

    order = SalesOrder(
        organization_id=org_id,
        order_number=f"SO-{uuid4().hex[:8].upper()}",
        branch_id=branch.id,
        warehouse_id=payload.warehouse_id,
        customer_id=payload.customer_id,
        salesperson_user_id=actor_id,
        channel=payload.channel,
        status="confirmed",
        notes=payload.notes,
    )
    db.add(order)
    await db.flush()

    subtotal = Decimal("0.00")
    discount_total = Decimal("0.00")
    tax_total = Decimal("0.00")

    for line in payload.items:
        pair = (
            await db.execute(
                select(ProductVariant, Product)
                .join(Product, ProductVariant.product_id == Product.id)
                .where(
                    ProductVariant.id == line.variant_id,
                    ProductVariant.organization_id == org_id,
                )
            )
        ).first()
        if not pair:
            raise NotFoundError(f"Variant '{line.variant_id}' not found.")
        variant, product = pair

        gross = (variant.unit_price * Decimal(line.quantity)).quantize(Decimal("0.01"))
        disc = min(line.discount_amount, gross)
        taxable = gross - disc
        rate = product.base_tax_rate_pct if product.base_tax_rate_pct > 0 else branch.tax_rate_pct
        tax = (taxable * rate / Decimal("100")).quantize(Decimal("0.01"))
        line_total = (taxable + tax).quantize(Decimal("0.01"))

        db.add(
            SalesOrderItem(
                organization_id=org_id,
                order_id=order.id,
                variant_id=variant.id,
                sku=variant.sku,
                quantity=line.quantity,
                unit_price=variant.unit_price,
                discount_amount=disc,
                tax_amount=tax,
                line_total=line_total,
            )
        )
        await apply_stock_movement(
            db,
            org_id=org_id,
            warehouse_id=payload.warehouse_id,
            variant_id=variant.id,
            quantity_delta=-line.quantity,
            movement_type="sale",
            reference_type="sales_order",
            reference_id=order.id,
            actor_id=actor_id,
            notes=f"Sales Order {order.order_number}",
        )
        subtotal += gross
        discount_total += disc
        tax_total += tax

    order.subtotal = subtotal.quantize(Decimal("0.01"))
    order.discount_total = discount_total.quantize(Decimal("0.01"))
    order.tax_total = tax_total.quantize(Decimal("0.01"))
    order.grand_total = (order.subtotal - order.discount_total + order.tax_total).quantize(
        Decimal("0.01")
    )
    await db.flush()
    return await get_sales_order_or_404(db, org_id, order.id)


async def get_sales_order_or_404(db: AsyncSession, org_id: str, order_id: str) -> SalesOrder:
    stmt = (
        select(SalesOrder)
        .where(SalesOrder.id == order_id, SalesOrder.organization_id == org_id)
        .options(selectinload(SalesOrder.items))
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if not order:
        raise NotFoundError("Sales order not found.")
    return order


async def update_sales_order_status(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    order_id: str,
    payload: SalesOrderStatusUpdate,
) -> SalesOrder:
    order = await get_sales_order_or_404(db, org_id, order_id)
    if order.status == "cancelled":
        raise ValidationError("Cancelled orders cannot transition status.")

    if payload.status == "cancelled" and order.status != "cancelled":
        for item in order.items:
            await apply_stock_movement(
                db,
                org_id=org_id,
                warehouse_id=order.warehouse_id,
                variant_id=item.variant_id,
                quantity_delta=item.quantity,
                movement_type="return",
                reference_type="sales_order_cancel",
                reference_id=order.id,
                actor_id=actor_id,
                notes=f"Cancelled SO {order.order_number}",
            )

    order.status = payload.status
    await db.flush()
    return await get_sales_order_or_404(db, org_id, order.id)


async def create_return_request(
    db: AsyncSession,
    org_id: str,
    payload: ReturnRequestCreate,
) -> ReturnRequest:
    await get_branch_or_404(db, org_id, payload.branch_id)
    await get_warehouse_or_404(db, org_id, payload.warehouse_id)

    total_refund = sum(
        (it.refund_unit_amount * Decimal(it.quantity) for it in payload.items),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))

    # Rule-based suspicious return anomaly screening
    suspicious_flags: list[str] = []
    if total_refund >= Decimal("500.00"):
        suspicious_flags.append("high_value_return")
    if payload.reason_category == "defective" and all(
        it.condition == "new_sealed" for it in payload.items
    ):
        suspicious_flags.append("defective_claim_on_sealed_item")

    if payload.customer_id:
        prior_count = int(
            (
                await db.execute(
                    select(func.count())
                    .select_from(ReturnRequest)
                    .where(
                        ReturnRequest.organization_id == org_id,
                        ReturnRequest.customer_id == payload.customer_id,
                    )
                )
            ).scalar_one()
            or 0
        )
        if prior_count >= 3:
            suspicious_flags.append("repeat_return_velocity")

    ret = ReturnRequest(
        organization_id=org_id,
        return_number=f"RET-{uuid4().hex[:8].upper()}",
        source_type=payload.source_type,
        source_order_id=payload.source_order_id,
        branch_id=payload.branch_id,
        warehouse_id=payload.warehouse_id,
        customer_id=payload.customer_id,
        status="requested",
        reason_category=payload.reason_category,
        resolution_type=payload.resolution_type,
        refund_amount=total_refund,
        is_suspicious=bool(suspicious_flags),
        suspicious_reason=", ".join(suspicious_flags),
        notes=payload.notes,
    )
    db.add(ret)
    await db.flush()

    for line in payload.items:
        db.add(
            ReturnRequestItem(
                organization_id=org_id,
                return_request_id=ret.id,
                variant_id=line.variant_id,
                quantity=line.quantity,
                condition=line.condition,
                restockable=line.restockable,
                refund_unit_amount=line.refund_unit_amount,
            )
        )
    await db.flush()
    return await get_return_or_404(db, org_id, ret.id)


async def get_return_or_404(db: AsyncSession, org_id: str, return_id: str) -> ReturnRequest:
    stmt = (
        select(ReturnRequest)
        .where(ReturnRequest.id == return_id, ReturnRequest.organization_id == org_id)
        .options(selectinload(ReturnRequest.items))
    )
    ret = (await db.execute(stmt)).scalar_one_or_none()
    if not ret:
        raise NotFoundError("Return request not found.")
    return ret


async def approve_and_complete_return(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    return_id: str,
    approve: bool,
) -> ReturnRequest:
    ret = await get_return_or_404(db, org_id, return_id)
    if ret.status != "requested":
        raise ValidationError(f"Return request already processed (status={ret.status}).")

    ret.approved_by_user_id = actor_id
    if not approve:
        ret.status = "rejected"
        await db.flush()
        return await get_return_or_404(db, org_id, ret.id)

    for item in ret.items:
        if item.restockable and item.condition in {"new_sealed", "opened_good"}:
            await apply_stock_movement(
                db,
                org_id=org_id,
                warehouse_id=ret.warehouse_id,
                variant_id=item.variant_id,
                quantity_delta=item.quantity,
                movement_type="return",
                reference_type="return_request",
                reference_id=ret.id,
                actor_id=actor_id,
                notes=f"Approved return {ret.return_number}",
            )

    ret.status = "completed"
    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="returns.completed",
        resource_type="return_request",
        resource_id=ret.id,
        details={"refund_amount": str(ret.refund_amount), "is_suspicious": ret.is_suspicious},
    )
    await db.flush()
    return await get_return_or_404(db, org_id, ret.id)


async def salesperson_performance(db: AsyncSession, org_id: str) -> list[SalespersonPerformanceRow]:
    stmt = (
        select(
            SalesOrder.salesperson_user_id,
            func.count(SalesOrder.id),
            func.coalesce(func.sum(SalesOrder.grand_total), 0),
        )
        .where(
            SalesOrder.organization_id == org_id,
            SalesOrder.status != "cancelled",
            SalesOrder.salesperson_user_id.is_not(None),
        )
        .group_by(SalesOrder.salesperson_user_id)
    )
    rows = (await db.execute(stmt)).all()
    results: list[SalespersonPerformanceRow] = []
    for uid, cnt, rev in rows:
        rev_dec = Decimal(str(rev)).quantize(Decimal("0.01"))
        avg_val = (rev_dec / Decimal(cnt)).quantize(Decimal("0.01")) if cnt > 0 else Decimal("0.00")
        results.append(
            SalespersonPerformanceRow(
                user_id=uid,
                orders_count=int(cnt),
                total_revenue=rev_dec,
                avg_order_value=avg_val,
            )
        )
    return sorted(results, key=lambda r: r.total_revenue, reverse=True)


async def compute_return_analytics(db: AsyncSession, org_id: str) -> ReturnAnalyticsSummary:
    rows = list(
        (
            await db.execute(
                select(ReturnRequest).where(ReturnRequest.organization_id == org_id)
            )
        )
        .scalars()
        .all()
    )
    completed = [r for r in rows if r.status in {"approved", "completed"}]
    total_val = sum((r.refund_amount for r in completed), Decimal("0.00")).quantize(
        Decimal("0.01")
    )
    return ReturnAnalyticsSummary(
        total_returns=len(rows),
        approved_or_completed=len(completed),
        suspicious_count=sum(1 for r in rows if r.is_suspicious),
        total_refund_value=total_val,
        by_reason=dict(Counter(r.reason_category for r in rows)),
    )
