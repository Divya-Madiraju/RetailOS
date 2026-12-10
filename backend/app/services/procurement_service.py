"""Supplier, quotation, purchase order, goods receipt, payment, and performance service."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.procurement import (
    GoodsReceipt,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierPayment,
    SupplierQuotation,
)
from app.schemas.procurement import (
    GoodsReceiptCreate,
    PurchaseOrderCreate,
    SupplierCreate,
    SupplierPaymentCreate,
    SupplierQuotationCreate,
    SupplierScorecard,
)
from app.services.inventory_service import apply_stock_movement, get_warehouse_or_404


async def create_supplier(db: AsyncSession, org_id: str, payload: SupplierCreate) -> Supplier:
    dup = (
        await db.execute(
            select(Supplier).where(
                Supplier.organization_id == org_id,
                Supplier.code == payload.code.upper(),
            )
        )
    ).scalar_one_or_none()
    if dup:
        raise ConflictError(f"Supplier code '{payload.code.upper()}' already exists.")

    sup = Supplier(
        organization_id=org_id,
        code=payload.code.upper(),
        name=payload.name,
        contact_name=payload.contact_name,
        email=payload.email,
        phone=payload.phone,
        address=payload.address,
        payment_terms_days=payload.payment_terms_days,
        lead_time_days=payload.lead_time_days,
    )
    db.add(sup)
    await db.flush()
    return sup


async def get_supplier_or_404(db: AsyncSession, org_id: str, supplier_id: str) -> Supplier:
    sup = (
        await db.execute(
            select(Supplier).where(
                Supplier.id == supplier_id,
                Supplier.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not sup:
        raise NotFoundError("Supplier not found.")
    return sup


async def create_quotation(
    db: AsyncSession, org_id: str, payload: SupplierQuotationCreate
) -> SupplierQuotation:
    await get_supplier_or_404(db, org_id, payload.supplier_id)
    quote = SupplierQuotation(organization_id=org_id, **payload.model_dump())
    db.add(quote)
    await db.flush()
    return quote


async def create_purchase_order(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: PurchaseOrderCreate,
) -> PurchaseOrder:
    await get_supplier_or_404(db, org_id, payload.supplier_id)
    await get_warehouse_or_404(db, org_id, payload.warehouse_id)

    po = PurchaseOrder(
        organization_id=org_id,
        po_number=f"PO-{uuid4().hex[:8].upper()}",
        supplier_id=payload.supplier_id,
        warehouse_id=payload.warehouse_id,
        created_by_user_id=actor_id,
        status="draft",
        expected_delivery_date=payload.expected_delivery_date,
        tax_amount=payload.tax_amount,
        notes=payload.notes,
    )
    db.add(po)
    await db.flush()

    subtotal = Decimal("0.00")
    for item in payload.items:
        line_total = (Decimal(item.quantity_ordered) * item.unit_cost).quantize(Decimal("0.01"))
        db.add(
            PurchaseOrderItem(
                organization_id=org_id,
                po_id=po.id,
                variant_id=item.variant_id,
                quantity_ordered=item.quantity_ordered,
                unit_cost=item.unit_cost,
                line_total=line_total,
            )
        )
        subtotal += line_total

    po.subtotal = subtotal.quantize(Decimal("0.01"))
    po.total_amount = (po.subtotal + payload.tax_amount).quantize(Decimal("0.01"))
    await db.flush()
    return await get_po_or_404(db, org_id, po.id)


async def get_po_or_404(db: AsyncSession, org_id: str, po_id: str) -> PurchaseOrder:
    stmt = (
        select(PurchaseOrder)
        .where(PurchaseOrder.id == po_id, PurchaseOrder.organization_id == org_id)
        .options(selectinload(PurchaseOrder.items))
    )
    po = (await db.execute(stmt)).scalar_one_or_none()
    if not po:
        raise NotFoundError("Purchase order not found.")
    return po


async def approve_purchase_order(
    db: AsyncSession, org_id: str, actor_id: str, po_id: str
) -> PurchaseOrder:
    po = await get_po_or_404(db, org_id, po_id)
    if po.status != "draft":
        raise ValidationError(f"Cannot approve PO in '{po.status}' status.")
    po.status = "ordered"
    po.approved_by_user_id = actor_id
    await db.flush()
    return await get_po_or_404(db, org_id, po.id)


async def receive_goods(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    po_id: str,
    payload: GoodsReceiptCreate,
) -> GoodsReceipt:
    po = await get_po_or_404(db, org_id, po_id)
    if po.status not in {"ordered", "partially_received"}:
        raise ValidationError(f"PO must be ordered before receiving goods (status={po.status}).")

    items_by_id = {it.id: it for it in po.items}
    grn = GoodsReceipt(
        organization_id=org_id,
        receipt_number=f"GRN-{uuid4().hex[:8].upper()}",
        po_id=po.id,
        warehouse_id=po.warehouse_id,
        received_by_user_id=actor_id,
        notes=payload.notes,
    )
    db.add(grn)
    await db.flush()

    for line in payload.items:
        po_item = items_by_id.get(line.po_item_id)
        if not po_item:
            raise NotFoundError(f"PO item '{line.po_item_id}' not found.")
        remaining = po_item.quantity_ordered - po_item.quantity_received
        if line.quantity_received > remaining:
            raise ValidationError(
                f"Received quantity ({line.quantity_received}) exceeds remaining ({remaining})."
            )
        po_item.quantity_received += line.quantity_received
        await apply_stock_movement(
            db,
            org_id=org_id,
            warehouse_id=po.warehouse_id,
            variant_id=po_item.variant_id,
            quantity_delta=line.quantity_received,
            movement_type="receive",
            unit_cost=po_item.unit_cost,
            reference_type="purchase_order",
            reference_id=po.id,
            actor_id=actor_id,
            batch_number=line.batch_number,
            expiry_date=line.expiry_date,
            notes=f"GRN {grn.receipt_number} for {po.po_number}",
        )

    po.actual_delivery_date = payload.delivery_date or date.today()
    all_received = all(it.quantity_received >= it.quantity_ordered for it in po.items)
    po.status = "received" if all_received else "partially_received"
    await db.flush()
    return grn


async def record_supplier_payment(
    db: AsyncSession, org_id: str, payload: SupplierPaymentCreate
) -> SupplierPayment:
    await get_supplier_or_404(db, org_id, payload.supplier_id)
    if payload.po_id:
        await get_po_or_404(db, org_id, payload.po_id)
    pmt = SupplierPayment(organization_id=org_id, **payload.model_dump())
    db.add(pmt)
    await db.flush()
    return pmt


async def compute_supplier_scorecards(db: AsyncSession, org_id: str) -> list[SupplierScorecard]:
    suppliers = list(
        (
            await db.execute(
                select(Supplier).where(Supplier.organization_id == org_id).order_by(Supplier.code)
            )
        )
        .scalars()
        .all()
    )
    pos = list(
        (
            await db.execute(
                select(PurchaseOrder)
                .where(PurchaseOrder.organization_id == org_id)
                .options(selectinload(PurchaseOrder.items))
            )
        )
        .scalars()
        .all()
    )
    payments = list(
        (
            await db.execute(
                select(SupplierPayment).where(SupplierPayment.organization_id == org_id)
            )
        )
        .scalars()
        .all()
    )

    scorecards: list[SupplierScorecard] = []
    for sup in suppliers:
        sup_pos = [p for p in pos if p.supplier_id == sup.id and p.status != "cancelled"]
        completed = [p for p in sup_pos if p.status == "received"]
        on_time = [
            p
            for p in completed
            if p.expected_delivery_date is None
            or (p.actual_delivery_date and p.actual_delivery_date <= p.expected_delivery_date)
        ]
        ordered_units = sum(it.quantity_ordered for p in sup_pos for it in p.items)
        received_units = sum(it.quantity_received for p in sup_pos for it in p.items)

        on_time_rate = (
            (Decimal(len(on_time)) / Decimal(len(completed)) * Decimal("100")).quantize(
                Decimal("0.01")
            )
            if completed
            else Decimal("100.00")
        )
        fulfillment_rate = (
            (Decimal(received_units) / Decimal(ordered_units) * Decimal("100")).quantize(
                Decimal("0.01")
            )
            if ordered_units > 0
            else Decimal("100.00")
        )
        total_spend = sum((p.total_amount for p in sup_pos), Decimal("0.00")).quantize(
            Decimal("0.01")
        )
        total_paid = sum(
            (pm.amount for pm in payments if pm.supplier_id == sup.id), Decimal("0.00")
        ).quantize(Decimal("0.01"))
        raw_score = (on_time_rate * Decimal("0.6")) + (fulfillment_rate * Decimal("0.4"))
        perf_score = raw_score.quantize(Decimal("0.01"))
        scorecards.append(
            SupplierScorecard(
                supplier_id=sup.id,
                supplier_code=sup.code,
                supplier_name=sup.name,
                total_orders=len(sup_pos),
                completed_orders=len(completed),
                on_time_delivery_rate_pct=on_time_rate,
                fulfillment_rate_pct=fulfillment_rate,
                total_spend=total_spend,
                total_paid=total_paid,
                outstanding_balance=(total_spend - total_paid).quantize(Decimal("0.01")),
                performance_score=perf_score,
            )
        )
    return sorted(scorecards, key=lambda s: s.performance_score, reverse=True)
