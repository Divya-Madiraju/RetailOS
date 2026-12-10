"""POS terminal checkout, register shifts, multi-tender payments, receipts, and refunds."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.security import compute_hmac_signature
from app.models.catalog import Product, ProductBundleItem, ProductVariant
from app.models.pos import (
    CashRegister,
    POSOrder,
    POSOrderItem,
    POSPayment,
    RegisterSession,
)
from app.models.store import StoreBranch
from app.schemas.pos import (
    CashRegisterCreate,
    CloseRegisterSessionRequest,
    OpenRegisterSessionRequest,
    POSCheckoutRequest,
    POSPaymentInput,
    POSRefundRequest,
)
from app.services.auth_service import record_audit_log
from app.services.inventory_service import apply_stock_movement, get_warehouse_or_404
from app.services.store_service import get_branch_or_404


async def create_register(
    db: AsyncSession,
    org_id: str,
    payload: CashRegisterCreate,
) -> CashRegister:
    await get_branch_or_404(db, org_id, payload.branch_id)
    await get_warehouse_or_404(db, org_id, payload.warehouse_id)
    dup = (
        await db.execute(
            select(CashRegister).where(
                CashRegister.organization_id == org_id,
                CashRegister.code == payload.code.upper(),
            )
        )
    ).scalar_one_or_none()
    if dup:
        raise ConflictError(f"Register code '{payload.code.upper()}' already exists.")

    reg = CashRegister(
        organization_id=org_id,
        branch_id=payload.branch_id,
        warehouse_id=payload.warehouse_id,
        code=payload.code.upper(),
        name=payload.name,
    )
    db.add(reg)
    await db.flush()
    return reg


async def open_register_session(
    db: AsyncSession,
    org_id: str,
    cashier_id: str,
    payload: OpenRegisterSessionRequest,
) -> RegisterSession:
    reg = (
        await db.execute(
            select(CashRegister).where(
                CashRegister.id == payload.register_id,
                CashRegister.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not reg:
        raise NotFoundError("Cash register not found.")

    active = (
        await db.execute(
            select(RegisterSession).where(
                RegisterSession.register_id == reg.id,
                RegisterSession.status == "open",
            )
        )
    ).scalar_one_or_none()
    if active:
        raise ConflictError("Register already has an open session.")

    sess = RegisterSession(
        organization_id=org_id,
        register_id=reg.id,
        cashier_user_id=cashier_id,
        status="open",
        opening_float=payload.opening_float,
        expected_cash=payload.opening_float,
    )
    db.add(sess)
    await db.flush()
    return sess


async def close_register_session(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    session_id: str,
    payload: CloseRegisterSessionRequest,
) -> RegisterSession:
    sess = (
        await db.execute(
            select(RegisterSession).where(
                RegisterSession.id == session_id,
                RegisterSession.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not sess:
        raise NotFoundError("Register session not found.")
    if sess.status != "open":
        raise ValidationError("Register session is already closed.")

    sess.actual_counted_cash = payload.actual_counted_cash
    sess.variance = (payload.actual_counted_cash - sess.expected_cash).quantize(Decimal("0.01"))
    sess.status = "closed"
    sess.closed_at = datetime.now(UTC)
    sess.closing_notes = payload.closing_notes
    await db.flush()

    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="pos.register_closed",
        resource_type="register_session",
        resource_id=sess.id,
        details={
            "expected_cash": str(sess.expected_cash),
            "actual_cash": str(sess.actual_counted_cash),
            "variance": str(sess.variance),
        },
    )
    return sess


async def _deduct_variant_or_bundle_stock(
    db: AsyncSession,
    *,
    org_id: str,
    warehouse_id: str,
    variant: ProductVariant,
    product: Product,
    quantity: int,
    order_id: str,
    actor_id: str,
) -> None:
    if product.is_bundle:
        bundle_items = list(
            (
                await db.execute(
                    select(ProductBundleItem).where(
                        ProductBundleItem.bundle_product_id == product.id
                    )
                )
            )
            .scalars()
            .all()
        )
        if bundle_items:
            for bi in bundle_items:
                await apply_stock_movement(
                    db,
                    org_id=org_id,
                    warehouse_id=warehouse_id,
                    variant_id=bi.component_variant_id,
                    quantity_delta=-(bi.quantity * quantity),
                    movement_type="sale",
                    reference_type="pos_order",
                    reference_id=order_id,
                    actor_id=actor_id,
                    notes=f"Bundle sale ({variant.sku})",
                )
            return

    await apply_stock_movement(
        db,
        org_id=org_id,
        warehouse_id=warehouse_id,
        variant_id=variant.id,
        quantity_delta=-quantity,
        movement_type="sale",
        reference_type="pos_order",
        reference_id=order_id,
        actor_id=actor_id,
        notes=f"POS sale ({variant.sku})",
    )


def _apply_session_payment_totals(sess: RegisterSession, method: str, net_amount: Decimal) -> None:
    if method == "cash":
        sess.total_cash_sales = (sess.total_cash_sales + net_amount).quantize(Decimal("0.01"))
        sess.expected_cash = (sess.expected_cash + net_amount).quantize(Decimal("0.01"))
    elif method == "card":
        sess.total_card_sales = (sess.total_card_sales + net_amount).quantize(Decimal("0.01"))
    else:
        sess.total_digital_sales = (sess.total_digital_sales + net_amount).quantize(Decimal("0.01"))


async def create_pos_order(
    db: AsyncSession,
    org_id: str,
    cashier_id: str,
    payload: POSCheckoutRequest,
) -> POSOrder:
    sess = (
        await db.execute(
            select(RegisterSession).where(
                RegisterSession.id == payload.register_session_id,
                RegisterSession.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not sess or sess.status != "open":
        raise ValidationError("An open register session is required for POS checkout.")

    reg = (
        await db.execute(select(CashRegister).where(CashRegister.id == sess.register_id))
    ).scalar_one()
    branch: StoreBranch = await get_branch_or_404(db, org_id, reg.branch_id)

    order_num = f"POS-{uuid4().hex[:8].upper()}"
    receipt_num = f"RCP-{uuid4().hex[:8].upper()}"
    order = POSOrder(
        organization_id=org_id,
        branch_id=reg.branch_id,
        warehouse_id=reg.warehouse_id,
        register_id=reg.id,
        register_session_id=sess.id,
        cashier_user_id=cashier_id,
        customer_id=payload.customer_id,
        order_number=order_num,
        receipt_number=receipt_num,
        status="held" if payload.hold_order else "completed",
        notes=payload.notes,
    )
    db.add(order)
    await db.flush()

    subtotal = Decimal("0.00")
    line_discount_total = Decimal("0.00")
    tax_total = Decimal("0.00")

    for line in payload.items:
        stmt = (
            select(ProductVariant, Product)
            .join(Product, ProductVariant.product_id == Product.id)
            .where(
                ProductVariant.id == line.variant_id,
                ProductVariant.organization_id == org_id,
            )
        )
        pair = (await db.execute(stmt)).first()
        if not pair:
            raise NotFoundError(f"Product variant '{line.variant_id}' not found.")
        variant, product = pair

        gross_line = (variant.unit_price * Decimal(line.quantity)).quantize(Decimal("0.01"))
        discount = min(line.discount_amount, gross_line)
        taxable_line = gross_line - discount
        tax_rate = (
            product.base_tax_rate_pct if product.base_tax_rate_pct > 0 else branch.tax_rate_pct
        )
        line_tax = (taxable_line * tax_rate / Decimal("100")).quantize(Decimal("0.01"))
        line_total = (taxable_line + line_tax).quantize(Decimal("0.01"))

        db.add(
            POSOrderItem(
                organization_id=org_id,
                order_id=order.id,
                variant_id=variant.id,
                sku=variant.sku,
                product_name=f"{product.name} - {variant.name}",
                quantity=line.quantity,
                unit_price=variant.unit_price,
                discount_amount=discount,
                tax_rate_pct=tax_rate,
                tax_amount=line_tax,
                line_total=line_total,
            )
        )
        subtotal += gross_line
        line_discount_total += discount
        tax_total += line_tax

        if not payload.hold_order:
            await _deduct_variant_or_bundle_stock(
                db,
                org_id=org_id,
                warehouse_id=reg.warehouse_id,
                variant=variant,
                product=product,
                quantity=line.quantity,
                order_id=order.id,
                actor_id=cashier_id,
            )

    remaining_after_lines = max(Decimal("0.00"), subtotal - line_discount_total)
    order_discount = min(payload.order_discount_amount, remaining_after_lines)
    total_discounts = (line_discount_total + order_discount).quantize(Decimal("0.01"))
    grand_total = max(
        Decimal("0.00"), (subtotal - total_discounts + tax_total).quantize(Decimal("0.01"))
    )

    order.subtotal = subtotal.quantize(Decimal("0.01"))
    order.discount_total = total_discounts
    order.tax_total = tax_total.quantize(Decimal("0.01"))
    order.grand_total = grand_total

    if not payload.hold_order:
        await _settle_order_payments(db, org_id, order, sess, payload.payments)

    order.receipt_signature = compute_hmac_signature(
        f"{order.order_number}:{order.grand_total}:{order.status}",
        get_settings().secret_key,
    )
    await db.flush()
    return await get_pos_order_or_404(db, org_id, order.id)


async def _settle_order_payments(
    db: AsyncSession,
    org_id: str,
    order: POSOrder,
    sess: RegisterSession,
    payments: list[POSPaymentInput],
) -> None:
    if not payments:
        raise ValidationError("At least one payment tender is required to complete checkout.")

    total_tendered = sum((p.amount for p in payments), Decimal("0.00")).quantize(Decimal("0.01"))
    if total_tendered < order.grand_total:
        raise ValidationError(
            f"Tendered amount ({total_tendered}) is less than grand total ({order.grand_total})."
        )

    change_due = (total_tendered - order.grand_total).quantize(Decimal("0.01"))
    order.amount_paid = total_tendered
    order.change_due = change_due

    # Allocate net cash after change due to expected cash drawer
    remaining_change = change_due
    for p in payments:
        db.add(
            POSPayment(
                organization_id=org_id,
                order_id=order.id,
                method=p.method,
                amount=p.amount,
                reference_code=p.reference_code,
                status="captured",
            )
        )
        net_amt = p.amount
        if p.method == "cash" and remaining_change > 0:
            deduct = min(net_amt, remaining_change)
            net_amt -= deduct
            remaining_change -= deduct
        _apply_session_payment_totals(sess, p.method, net_amt)


async def get_pos_order_or_404(db: AsyncSession, org_id: str, order_id: str) -> POSOrder:
    stmt = (
        select(POSOrder)
        .where(POSOrder.id == order_id, POSOrder.organization_id == org_id)
        .options(selectinload(POSOrder.items), selectinload(POSOrder.payments))
    )
    order = (await db.execute(stmt)).scalar_one_or_none()
    if not order:
        raise NotFoundError("POS order not found.")
    return order


async def complete_held_order(
    db: AsyncSession,
    org_id: str,
    cashier_id: str,
    order_id: str,
    payments: list[POSPaymentInput],
) -> POSOrder:
    order = await get_pos_order_or_404(db, org_id, order_id)
    if order.status != "held":
        raise ValidationError("Only held orders can be resumed and completed.")

    sess = (
        await db.execute(
            select(RegisterSession).where(RegisterSession.id == order.register_session_id)
        )
    ).scalar_one()
    if sess.status != "open":
        raise ValidationError("Original register session is closed.")

    for item in order.items:
        pair = (
            await db.execute(
                select(ProductVariant, Product)
                .join(Product, ProductVariant.product_id == Product.id)
                .where(ProductVariant.id == item.variant_id)
            )
        ).first()
        if pair:
            await _deduct_variant_or_bundle_stock(
                db,
                org_id=org_id,
                warehouse_id=order.warehouse_id,
                variant=pair[0],
                product=pair[1],
                quantity=item.quantity,
                order_id=order.id,
                actor_id=cashier_id,
            )

    order.status = "completed"
    await _settle_order_payments(db, org_id, order, sess, payments)
    await db.flush()
    return await get_pos_order_or_404(db, org_id, order.id)


async def cancel_pos_order(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    order_id: str,
) -> POSOrder:
    order = await get_pos_order_or_404(db, org_id, order_id)
    if order.status not in {"held", "completed"}:
        raise ValidationError(f"Cannot cancel order in '{order.status}' status.")

    if order.status == "completed":
        for item in order.items:
            restock_qty = item.quantity - item.refunded_quantity
            if restock_qty > 0:
                await apply_stock_movement(
                    db,
                    org_id=org_id,
                    warehouse_id=order.warehouse_id,
                    variant_id=item.variant_id,
                    quantity_delta=restock_qty,
                    movement_type="return",
                    reference_type="pos_order_cancel",
                    reference_id=order.id,
                    actor_id=actor_id,
                    notes=f"Cancelled POS order {order.order_number}",
                )

    order.status = "cancelled"
    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="pos.order_cancelled",
        resource_type="pos_order",
        resource_id=order.id,
        details={"order_number": order.order_number},
    )
    await db.flush()
    return await get_pos_order_or_404(db, org_id, order.id)


async def refund_pos_order(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    order_id: str,
    payload: POSRefundRequest,
) -> POSOrder:
    order = await get_pos_order_or_404(db, org_id, order_id)
    if order.status not in {"completed", "partially_refunded"}:
        raise ValidationError("Only completed orders can be refunded.")

    items_by_id = {it.id: it for it in order.items}
    refund_total = Decimal("0.00")

    for req_item in payload.items:
        item = items_by_id.get(req_item.order_item_id)
        if not item:
            raise NotFoundError(f"Order item '{req_item.order_item_id}' not found.")
        remaining = item.quantity - item.refunded_quantity
        if req_item.quantity > remaining:
            raise ValidationError(
                f"Refund quantity ({req_item.quantity}) exceeds remaining ({remaining})."
            )
        per_unit_total = (item.line_total / Decimal(item.quantity)).quantize(Decimal("0.01"))
        item_refund = (per_unit_total * Decimal(req_item.quantity)).quantize(Decimal("0.01"))
        item.refunded_quantity += req_item.quantity
        refund_total += item_refund

        if req_item.restock:
            await apply_stock_movement(
                db,
                org_id=org_id,
                warehouse_id=order.warehouse_id,
                variant_id=item.variant_id,
                quantity_delta=req_item.quantity,
                movement_type="return",
                reference_type="pos_refund",
                reference_id=order.id,
                actor_id=actor_id,
                notes=f"POS refund: {payload.reason}",
            )

    db.add(
        POSPayment(
            organization_id=org_id,
            order_id=order.id,
            method=payload.refund_method,
            amount=-refund_total,
            reference_code=f"REF-{uuid4().hex[:6].upper()}",
            status="refunded",
        )
    )

    sess = (
        await db.execute(
            select(RegisterSession).where(RegisterSession.id == order.register_session_id)
        )
    ).scalar_one()
    sess.total_refunds = (sess.total_refunds + refund_total).quantize(Decimal("0.01"))
    if payload.refund_method == "cash":
        sess.expected_cash = max(
            Decimal("0.00"), (sess.expected_cash - refund_total).quantize(Decimal("0.01"))
        )

    all_refunded = all(it.refunded_quantity >= it.quantity for it in order.items)
    order.status = "refunded" if all_refunded else "partially_refunded"

    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="pos.order_refunded",
        resource_type="pos_order",
        resource_id=order.id,
        details={"refund_total": str(refund_total), "reason": payload.reason},
    )
    await db.flush()
    return await get_pos_order_or_404(db, org_id, order.id)
