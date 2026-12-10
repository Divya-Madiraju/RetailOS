"""Inventory control, weighted-average costing, transfers, expiry alerts, and reconciliation."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import (
    ConflictError,
    InsufficientStockError,
    NotFoundError,
    ValidationError,
)
from app.models.catalog import Product, ProductVariant
from app.models.inventory import (
    InventoryBalance,
    InventoryReconciliation,
    ReconciliationLine,
    StockBatch,
    StockMovement,
    StockTransfer,
    StockTransferItem,
    Warehouse,
)
from app.schemas.inventory import (
    InventoryAlertItem,
    InventoryReconciliationCreate,
    InventoryValuationSummary,
    StockAdjustRequest,
    StockTransferCreate,
    WarehouseCreate,
)


async def create_warehouse(db: AsyncSession, org_id: str, payload: WarehouseCreate) -> Warehouse:
    existing = (
        await db.execute(
            select(Warehouse).where(
                Warehouse.organization_id == org_id,
                Warehouse.code == payload.code.upper(),
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Warehouse code '{payload.code.upper()}' already exists.")

    wh = Warehouse(
        organization_id=org_id,
        branch_id=payload.branch_id,
        code=payload.code.upper(),
        name=payload.name,
        warehouse_type=payload.warehouse_type,
        address=payload.address,
        capacity_units=payload.capacity_units,
    )
    db.add(wh)
    await db.flush()
    return wh


async def get_warehouse_or_404(db: AsyncSession, org_id: str, warehouse_id: str) -> Warehouse:
    wh = (
        await db.execute(
            select(Warehouse).where(
                Warehouse.id == warehouse_id,
                Warehouse.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not wh:
        raise NotFoundError("Warehouse not found.")
    return wh


async def get_or_create_balance(
    db: AsyncSession,
    org_id: str,
    warehouse_id: str,
    variant_id: str,
) -> InventoryBalance:
    bal = (
        await db.execute(
            select(InventoryBalance).where(
                InventoryBalance.warehouse_id == warehouse_id,
                InventoryBalance.variant_id == variant_id,
            )
        )
    ).scalar_one_or_none()
    if bal:
        return bal

    bal = InventoryBalance(
        organization_id=org_id,
        warehouse_id=warehouse_id,
        variant_id=variant_id,
        quantity_on_hand=0,
        quantity_reserved=0,
        avg_unit_cost=Decimal("0.0000"),
    )
    db.add(bal)
    await db.flush()
    return bal


async def apply_stock_movement(
    db: AsyncSession,
    *,
    org_id: str,
    warehouse_id: str,
    variant_id: str,
    quantity_delta: int,
    movement_type: str,
    unit_cost: Decimal | None = None,
    reference_type: str = "",
    reference_id: str | None = None,
    actor_id: str | None = None,
    batch_number: str | None = None,
    expiry_date: date | None = None,
    notes: str = "",
) -> InventoryBalance:
    """Atomically update stock balance, weighted average cost, batch FEFO, and movement ledger."""
    await get_warehouse_or_404(db, org_id, warehouse_id)
    variant = (
        await db.execute(
            select(ProductVariant).where(
                ProductVariant.id == variant_id,
                ProductVariant.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not variant:
        raise NotFoundError("Product variant not found.")

    bal = await get_or_create_balance(db, org_id, warehouse_id, variant_id)
    new_qty = bal.quantity_on_hand + quantity_delta
    if new_qty < 0:
        raise InsufficientStockError(
            f"Insufficient stock for SKU '{variant.sku}': available={bal.quantity_available}, "
            f"requested={abs(quantity_delta)}",
            details={"sku": variant.sku, "available": bal.quantity_available},
        )

    effective_cost = unit_cost if unit_cost is not None else (
        bal.avg_unit_cost if bal.avg_unit_cost > 0 else variant.cost_price
    )

    # Recompute weighted average cost on inbound stock
    if quantity_delta > 0 and effective_cost > 0:
        old_val = Decimal(bal.quantity_on_hand) * bal.avg_unit_cost
        add_val = Decimal(quantity_delta) * effective_cost
        bal.avg_unit_cost = ((old_val + add_val) / Decimal(new_qty)).quantize(Decimal("0.0001"))

    bal.quantity_on_hand = new_qty

    if quantity_delta > 0 and (batch_number or expiry_date):
        db.add(
            StockBatch(
                organization_id=org_id,
                warehouse_id=warehouse_id,
                variant_id=variant_id,
                batch_number=batch_number or f"LOT-{uuid4().hex[:8].upper()}",
                expiry_date=expiry_date,
                quantity_remaining=quantity_delta,
                unit_cost=effective_cost,
            )
        )
    elif quantity_delta < 0:
        # Deduct from earliest expiring batches first (FEFO)
        remaining_to_deduct = abs(quantity_delta)
        batches = list(
            (
                await db.execute(
                    select(StockBatch)
                    .where(
                        StockBatch.warehouse_id == warehouse_id,
                        StockBatch.variant_id == variant_id,
                        StockBatch.quantity_remaining > 0,
                    )
                    .order_by(
                        StockBatch.expiry_date.asc().nulls_last(),
                        StockBatch.received_at.asc(),
                    )
                )
            )
            .scalars()
            .all()
        )
        for batch in batches:
            if remaining_to_deduct <= 0:
                break
            take = min(batch.quantity_remaining, remaining_to_deduct)
            batch.quantity_remaining -= take
            remaining_to_deduct -= take

    db.add(
        StockMovement(
            organization_id=org_id,
            warehouse_id=warehouse_id,
            variant_id=variant_id,
            movement_type=movement_type,
            quantity_delta=quantity_delta,
            balance_after=new_qty,
            unit_cost=effective_cost,
            reference_type=reference_type,
            reference_id=reference_id,
            performed_by_user_id=actor_id,
            notes=notes,
        )
    )
    await db.flush()
    return bal


async def adjust_stock(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: StockAdjustRequest,
) -> InventoryBalance:
    return await apply_stock_movement(
        db,
        org_id=org_id,
        warehouse_id=payload.warehouse_id,
        variant_id=payload.variant_id,
        quantity_delta=payload.quantity_delta,
        movement_type=payload.movement_type,
        unit_cost=payload.unit_cost,
        reference_type="manual_adjustment",
        actor_id=actor_id,
        batch_number=payload.batch_number,
        expiry_date=payload.expiry_date,
        notes=payload.notes,
    )


async def create_stock_transfer(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: StockTransferCreate,
) -> StockTransfer:
    if payload.from_warehouse_id == payload.to_warehouse_id:
        raise ValidationError("Source and destination warehouses must be different.")
    await get_warehouse_or_404(db, org_id, payload.from_warehouse_id)
    await get_warehouse_or_404(db, org_id, payload.to_warehouse_id)

    transfer = StockTransfer(
        organization_id=org_id,
        transfer_number=f"TRF-{uuid4().hex[:8].upper()}",
        from_warehouse_id=payload.from_warehouse_id,
        to_warehouse_id=payload.to_warehouse_id,
        status="draft",
        requested_by_user_id=actor_id,
        notes=payload.notes,
    )
    db.add(transfer)
    await db.flush()

    for item in payload.items:
        db.add(
            StockTransferItem(
                organization_id=org_id,
                transfer_id=transfer.id,
                variant_id=item.variant_id,
                quantity_requested=item.quantity_requested,
            )
        )
    await db.flush()
    return await get_transfer_or_404(db, org_id, transfer.id)


async def get_transfer_or_404(db: AsyncSession, org_id: str, transfer_id: str) -> StockTransfer:
    stmt = (
        select(StockTransfer)
        .where(StockTransfer.id == transfer_id, StockTransfer.organization_id == org_id)
        .options(selectinload(StockTransfer.items))
    )
    trf = (await db.execute(stmt)).scalar_one_or_none()
    if not trf:
        raise NotFoundError("Stock transfer not found.")
    return trf


async def dispatch_stock_transfer(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    transfer_id: str,
) -> StockTransfer:
    trf = await get_transfer_or_404(db, org_id, transfer_id)
    if trf.status != "draft":
        raise ValidationError(f"Cannot dispatch transfer in '{trf.status}' status.")

    for item in trf.items:
        await apply_stock_movement(
            db,
            org_id=org_id,
            warehouse_id=trf.from_warehouse_id,
            variant_id=item.variant_id,
            quantity_delta=-item.quantity_requested,
            movement_type="transfer_out",
            reference_type="stock_transfer",
            reference_id=trf.id,
            actor_id=actor_id,
            notes=f"Transfer {trf.transfer_number} dispatched",
        )
    trf.status = "in_transit"
    trf.dispatched_at = datetime.now(UTC)
    await db.flush()
    return await get_transfer_or_404(db, org_id, trf.id)


async def receive_stock_transfer(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    transfer_id: str,
) -> StockTransfer:
    trf = await get_transfer_or_404(db, org_id, transfer_id)
    if trf.status != "in_transit":
        raise ValidationError(f"Cannot receive transfer in '{trf.status}' status.")

    for item in trf.items:
        src_bal = await get_or_create_balance(db, org_id, trf.from_warehouse_id, item.variant_id)
        await apply_stock_movement(
            db,
            org_id=org_id,
            warehouse_id=trf.to_warehouse_id,
            variant_id=item.variant_id,
            quantity_delta=item.quantity_requested,
            movement_type="transfer_in",
            unit_cost=src_bal.avg_unit_cost if src_bal.avg_unit_cost > 0 else None,
            reference_type="stock_transfer",
            reference_id=trf.id,
            actor_id=actor_id,
            notes=f"Transfer {trf.transfer_number} received",
        )
        item.quantity_received = item.quantity_requested

    trf.status = "received"
    trf.received_at = datetime.now(UTC)
    await db.flush()
    return await get_transfer_or_404(db, org_id, trf.id)


async def reconcile_inventory(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: InventoryReconciliationCreate,
) -> InventoryReconciliation:
    await get_warehouse_or_404(db, org_id, payload.warehouse_id)
    rec = InventoryReconciliation(
        organization_id=org_id,
        warehouse_id=payload.warehouse_id,
        status="completed",
        conducted_by_user_id=actor_id,
        notes=payload.notes,
    )
    db.add(rec)
    await db.flush()

    total_var_units = 0
    total_var_value = Decimal("0.00")

    for count in payload.counts:
        bal = await get_or_create_balance(db, org_id, payload.warehouse_id, count.variant_id)
        sys_qty = bal.quantity_on_hand
        variance = count.counted_quantity - sys_qty
        var_val = (Decimal(variance) * bal.avg_unit_cost).quantize(Decimal("0.01"))
        db.add(
            ReconciliationLine(
                organization_id=org_id,
                reconciliation_id=rec.id,
                variant_id=count.variant_id,
                system_quantity=sys_qty,
                counted_quantity=count.counted_quantity,
                variance_quantity=variance,
                variance_value=var_val,
            )
        )
        if variance != 0:
            await apply_stock_movement(
                db,
                org_id=org_id,
                warehouse_id=payload.warehouse_id,
                variant_id=count.variant_id,
                quantity_delta=variance,
                movement_type="reconciliation",
                reference_type="reconciliation",
                reference_id=rec.id,
                actor_id=actor_id,
                notes="Physical cycle count variance",
            )
        bal.last_counted_at = datetime.now(UTC)
        total_var_units += variance
        total_var_value += var_val

    rec.total_variance_units = total_var_units
    rec.total_variance_value = total_var_value
    await db.flush()

    stmt = (
        select(InventoryReconciliation)
        .where(InventoryReconciliation.id == rec.id)
        .options(selectinload(InventoryReconciliation.lines))
    )
    return (await db.execute(stmt)).scalar_one()


async def get_inventory_alerts(
    db: AsyncSession,
    org_id: str,
    expiry_horizon_days: int = 30,
) -> list[InventoryAlertItem]:
    """Identify low-stock, overstock, and soon-to-expire inventory items."""
    stmt = (
        select(InventoryBalance, ProductVariant, Product)
        .join(ProductVariant, InventoryBalance.variant_id == ProductVariant.id)
        .join(Product, ProductVariant.product_id == Product.id)
        .where(InventoryBalance.organization_id == org_id)
    )
    rows = (await db.execute(stmt)).all()
    alerts: list[InventoryAlertItem] = []

    for bal, variant, product in rows:
        if bal.quantity_on_hand <= variant.reorder_point:
            alerts.append(
                InventoryAlertItem(
                    alert_type="low_stock",
                    warehouse_id=bal.warehouse_id,
                    variant_id=variant.id,
                    sku=variant.sku,
                    product_name=product.name,
                    quantity_on_hand=bal.quantity_on_hand,
                    threshold_or_days=variant.reorder_point,
                    detail=(
                        f"On hand ({bal.quantity_on_hand}) <= "
                        f"reorder point ({variant.reorder_point})"
                    ),
                )
            )
        elif bal.quantity_on_hand >= bal.overstock_threshold:
            alerts.append(
                InventoryAlertItem(
                    alert_type="overstock",
                    warehouse_id=bal.warehouse_id,
                    variant_id=variant.id,
                    sku=variant.sku,
                    product_name=product.name,
                    quantity_on_hand=bal.quantity_on_hand,
                    threshold_or_days=bal.overstock_threshold,
                    detail=(
                        f"On hand ({bal.quantity_on_hand}) >= "
                        f"overstock threshold ({bal.overstock_threshold})"
                    ),
                )
            )

    cutoff = date.today() + timedelta(days=expiry_horizon_days)
    exp_stmt = (
        select(StockBatch, ProductVariant, Product)
        .join(ProductVariant, StockBatch.variant_id == ProductVariant.id)
        .join(Product, ProductVariant.product_id == Product.id)
        .where(
            StockBatch.organization_id == org_id,
            StockBatch.quantity_remaining > 0,
            StockBatch.expiry_date.is_not(None),
            StockBatch.expiry_date <= cutoff,
        )
    )
    for batch, variant, product in (await db.execute(exp_stmt)).all():
        days_left = (batch.expiry_date - date.today()).days if batch.expiry_date else 0
        alerts.append(
            InventoryAlertItem(
                alert_type="expiring_soon",
                warehouse_id=batch.warehouse_id,
                variant_id=variant.id,
                sku=variant.sku,
                product_name=product.name,
                quantity_on_hand=batch.quantity_remaining,
                threshold_or_days=days_left,
                detail=f"Batch {batch.batch_number} expires on {batch.expiry_date}",
            )
        )
    return alerts


async def compute_inventory_valuation(
    db: AsyncSession,
    org_id: str,
    warehouse_id: str | None = None,
) -> InventoryValuationSummary:
    stmt = (
        select(InventoryBalance, ProductVariant)
        .join(ProductVariant, InventoryBalance.variant_id == ProductVariant.id)
        .where(InventoryBalance.organization_id == org_id)
    )
    if warehouse_id:
        stmt = stmt.where(InventoryBalance.warehouse_id == warehouse_id)

    rows = (await db.execute(stmt)).all()
    total_units = 0
    total_cost = Decimal("0.00")
    total_retail = Decimal("0.00")
    sku_ids: set[str] = set()

    for bal, variant in rows:
        if bal.quantity_on_hand <= 0:
            continue
        sku_ids.add(variant.id)
        total_units += bal.quantity_on_hand
        unit_cost = bal.avg_unit_cost if bal.avg_unit_cost > 0 else variant.cost_price
        total_cost += Decimal(bal.quantity_on_hand) * unit_cost
        total_retail += Decimal(bal.quantity_on_hand) * variant.unit_price

    total_cost_q = total_cost.quantize(Decimal("0.01"))
    total_retail_q = total_retail.quantize(Decimal("0.01"))
    return InventoryValuationSummary(
        total_skus=len(sku_ids),
        total_units=total_units,
        total_cost_value=total_cost_q,
        total_retail_value=total_retail_q,
        potential_gross_margin=(total_retail_q - total_cost_q).quantize(Decimal("0.01")),
    )
