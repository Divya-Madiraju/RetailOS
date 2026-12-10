"""Financial management: invoices, expenses, cash flow ledger, P&L, tax, and settlements."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError, ValidationError
from app.models.catalog import ProductVariant
from app.models.finance import (
    DailySettlement,
    ExpenseRecord,
    FinancialLedgerEntry,
    Invoice,
)
from app.models.pos import POSOrder, POSPayment
from app.models.sales import ReturnRequest, SalesOrder
from app.schemas.finance import (
    ExpenseCreate,
    InvoiceCreate,
    InvoicePaymentInput,
    ProfitAndLossReport,
)
from app.services.store_service import get_branch_or_404


async def create_invoice(db: AsyncSession, org_id: str, payload: InvoiceCreate) -> Invoice:
    grand = (payload.subtotal + payload.tax_total).quantize(Decimal("0.01"))
    inv = Invoice(
        organization_id=org_id,
        invoice_number=f"INV-{uuid4().hex[:8].upper()}",
        branch_id=payload.branch_id,
        customer_id=payload.customer_id,
        order_id=payload.order_id,
        status="issued",
        subtotal=payload.subtotal,
        tax_total=payload.tax_total,
        grand_total=grand,
        due_date=payload.due_date,
        notes=payload.notes,
    )
    db.add(inv)
    await db.flush()
    return inv


async def record_invoice_payment(
    db: AsyncSession, org_id: str, invoice_id: str, payload: InvoicePaymentInput
) -> Invoice:
    inv = (
        await db.execute(
            select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not inv:
        raise NotFoundError("Invoice not found.")
    if inv.status == "void":
        raise ValidationError("Cannot record payment on a voided invoice.")

    inv.amount_paid = (inv.amount_paid + payload.amount).quantize(Decimal("0.01"))
    if inv.amount_paid >= inv.grand_total:
        inv.status = "paid"

    db.add(
        FinancialLedgerEntry(
            organization_id=org_id,
            branch_id=inv.branch_id,
            entry_type="revenue",
            direction="inflow",
            amount=payload.amount,
            reference_type="invoice",
            reference_id=inv.id,
            description=f"Payment received for {inv.invoice_number}",
        )
    )
    await db.flush()
    return inv


async def record_expense(
    db: AsyncSession, org_id: str, actor_id: str, payload: ExpenseCreate
) -> ExpenseRecord:
    exp = ExpenseRecord(
        organization_id=org_id,
        branch_id=payload.branch_id,
        category=payload.category,
        vendor_name=payload.vendor_name,
        amount=payload.amount,
        tax_amount=payload.tax_amount,
        expense_date=payload.expense_date or date.today(),
        approved_by_user_id=actor_id,
        description=payload.description,
    )
    db.add(exp)
    await db.flush()

    db.add(
        FinancialLedgerEntry(
            organization_id=org_id,
            branch_id=payload.branch_id,
            entry_type="expense",
            direction="outflow",
            amount=(payload.amount + payload.tax_amount).quantize(Decimal("0.01")),
            reference_type="expense",
            reference_id=exp.id,
            description=f"{payload.category}: {payload.vendor_name or payload.description}",
        )
    )
    await db.flush()
    return exp


async def generate_daily_settlement(
    db: AsyncSession, org_id: str, branch_id: str, settlement_date: date
) -> DailySettlement:
    await get_branch_or_404(db, org_id, branch_id)

    pos_orders = list(
        (
            await db.execute(
                select(POSOrder)
                .where(
                    POSOrder.organization_id == org_id,
                    POSOrder.branch_id == branch_id,
                    POSOrder.status != "cancelled",
                )
                .options(selectinload(POSOrder.payments))
            )
        )
        .scalars()
        .all()
    )
    day_orders = [o for o in pos_orders if o.created_at.date() == settlement_date]

    gross_sales = sum((o.grand_total for o in day_orders), Decimal("0.00")).quantize(
        Decimal("0.01")
    )
    tax_collected = sum((o.tax_total for o in day_orders), Decimal("0.00")).quantize(
        Decimal("0.01")
    )
    refunds = sum(
        (abs(p.amount) for o in day_orders for p in o.payments if p.status == "refunded"),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))

    expenses = list(
        (
            await db.execute(
                select(ExpenseRecord).where(
                    ExpenseRecord.organization_id == org_id,
                    ExpenseRecord.branch_id == branch_id,
                    ExpenseRecord.expense_date == settlement_date,
                )
            )
        )
        .scalars()
        .all()
    )
    exp_total = sum((e.amount for e in expenses), Decimal("0.00")).quantize(Decimal("0.01"))
    net_settlement = (gross_sales - refunds - exp_total).quantize(Decimal("0.01"))

    existing = (
        await db.execute(
            select(DailySettlement).where(
                DailySettlement.branch_id == branch_id,
                DailySettlement.settlement_date == settlement_date,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.gross_sales = gross_sales
        existing.refunds_total = refunds
        existing.tax_collected = tax_collected
        existing.expenses_total = exp_total
        existing.net_settlement = net_settlement
        await db.flush()
        return existing

    ds = DailySettlement(
        organization_id=org_id,
        branch_id=branch_id,
        settlement_date=settlement_date,
        gross_sales=gross_sales,
        refunds_total=refunds,
        tax_collected=tax_collected,
        expenses_total=exp_total,
        net_settlement=net_settlement,
    )
    db.add(ds)
    await db.flush()
    return ds


async def compute_profit_and_loss(
    db: AsyncSession,
    org_id: str,
    branch_id: str | None = None,
) -> ProfitAndLossReport:
    """Compute organization or branch Profit & Loss, COGS, tax liability, and expense mix."""
    variants = {
        v.id: v
        for v in (
            await db.execute(
                select(ProductVariant).where(ProductVariant.organization_id == org_id)
            )
        )
        .scalars()
        .all()
    }

    pos_stmt = (
        select(POSOrder)
        .where(
            POSOrder.organization_id == org_id,
            POSOrder.status.in_(["completed", "partially_refunded", "refunded"]),
        )
        .options(selectinload(POSOrder.items))
    )
    so_stmt = (
        select(SalesOrder)
        .where(SalesOrder.organization_id == org_id, SalesOrder.status != "cancelled")
        .options(selectinload(SalesOrder.items))
    )
    exp_stmt = select(ExpenseRecord).where(ExpenseRecord.organization_id == org_id)
    ret_stmt = select(ReturnRequest).where(
        ReturnRequest.organization_id == org_id,
        ReturnRequest.status == "completed",
    )

    if branch_id:
        pos_stmt = pos_stmt.where(POSOrder.branch_id == branch_id)
        so_stmt = so_stmt.where(SalesOrder.branch_id == branch_id)
        exp_stmt = exp_stmt.where(ExpenseRecord.branch_id == branch_id)
        ret_stmt = ret_stmt.where(ReturnRequest.branch_id == branch_id)

    pos_orders = list((await db.execute(pos_stmt)).scalars().all())
    sales_orders = list((await db.execute(so_stmt)).scalars().all())
    expenses = list((await db.execute(exp_stmt)).scalars().all())
    returns = list((await db.execute(ret_stmt)).scalars().all())

    gross_sales = Decimal("0.00")
    tax_collected = Decimal("0.00")
    cogs = Decimal("0.00")

    for po in pos_orders:
        gross_sales += po.subtotal - po.discount_total
        tax_collected += po.tax_total
        for it in po.items:
            net_qty = max(0, it.quantity - it.refunded_quantity)
            v = variants.get(it.variant_id)
            if v:
                cogs += v.cost_price * Decimal(net_qty)

    for so in sales_orders:
        gross_sales += so.subtotal - so.discount_total
        tax_collected += so.tax_total
        for it in so.items:
            v = variants.get(it.variant_id)
            if v:
                cogs += v.cost_price * Decimal(it.quantity)

    pos_refunds = Decimal("0.00")
    if pos_orders:
        po_ids = [o.id for o in pos_orders]
        pmts = list(
            (
                await db.execute(
                    select(POSPayment).where(
                        POSPayment.order_id.in_(po_ids), POSPayment.status == "refunded"
                    )
                )
            )
            .scalars()
            .all()
        )
        pos_refunds = sum((abs(p.amount) for p in pmts), Decimal("0.00"))

    return_refunds = sum((r.refund_amount for r in returns), Decimal("0.00"))
    total_refunds = (pos_refunds + return_refunds).quantize(Decimal("0.01"))

    gross_sales_q = gross_sales.quantize(Decimal("0.01"))
    net_revenue = (gross_sales_q - total_refunds).quantize(Decimal("0.01"))
    cogs_q = cogs.quantize(Decimal("0.01"))
    gross_profit = (net_revenue - cogs_q).quantize(Decimal("0.01"))
    gross_margin_pct = (
        (gross_profit / net_revenue * Decimal("100")).quantize(Decimal("0.01"))
        if net_revenue > 0
        else Decimal("0.00")
    )

    exp_by_cat: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    tax_paid = Decimal("0.00")
    total_exp = Decimal("0.00")
    for e in expenses:
        exp_by_cat[e.category] = (exp_by_cat[e.category] + e.amount).quantize(Decimal("0.01"))
        total_exp += e.amount
        tax_paid += e.tax_amount

    total_exp_q = total_exp.quantize(Decimal("0.01"))
    net_income = (gross_profit - total_exp_q).quantize(Decimal("0.01"))
    tax_collected_q = tax_collected.quantize(Decimal("0.01"))
    tax_paid_q = tax_paid.quantize(Decimal("0.01"))

    return ProfitAndLossReport(
        gross_sales_revenue=gross_sales_q,
        refunds_and_returns=total_refunds,
        net_revenue=net_revenue,
        estimated_cogs=cogs_q,
        gross_profit=gross_profit,
        gross_margin_pct=gross_margin_pct,
        operating_expenses=total_exp_q,
        expenses_by_category=dict(exp_by_cat),
        net_operating_income=net_income,
        tax_collected=tax_collected_q,
        tax_paid_on_expenses=tax_paid_q,
        net_tax_liability=(tax_collected_q - tax_paid_q).quantize(Decimal("0.01")),
    )
