"""Billing and financial management endpoints: invoices, expenses, ledger, P&L, settlements."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.core.database import get_db
from app.models.finance import (
    ExpenseRecord,
    FinancialLedgerEntry,
    Invoice,
)
from app.models.identity import User
from app.schemas.finance import (
    DailySettlementRead,
    ExpenseCreate,
    ExpenseRead,
    FinancialLedgerRead,
    InvoiceCreate,
    InvoicePaymentInput,
    InvoiceRead,
    ProfitAndLossReport,
)
from app.services.finance_service import (
    compute_profit_and_loss,
    create_invoice,
    generate_daily_settlement,
    record_expense,
    record_invoice_payment,
)

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get("/invoices", response_model=list[InvoiceRead])
async def list_invoices(
    current_user: User = Depends(require_permissions("finance:read")),
    db: AsyncSession = Depends(get_db),
) -> list[InvoiceRead]:
    rows = list(
        (
            await db.execute(
                select(Invoice)
                .where(Invoice.organization_id == current_user.organization_id)
                .order_by(desc(Invoice.issued_at))
            )
        )
        .scalars()
        .all()
    )
    return [InvoiceRead.model_validate(r) for r in rows]


@router.post("/invoices", response_model=InvoiceRead, status_code=status.HTTP_201_CREATED)
async def create_invoice_endpoint(
    payload: InvoiceCreate,
    current_user: User = Depends(require_permissions("finance:write")),
    db: AsyncSession = Depends(get_db),
) -> InvoiceRead:
    inv = await create_invoice(db, current_user.organization_id, payload)
    return InvoiceRead.model_validate(inv)


@router.post("/invoices/{invoice_id}/payments", response_model=InvoiceRead)
async def pay_invoice_endpoint(
    invoice_id: str,
    payload: InvoicePaymentInput,
    current_user: User = Depends(require_permissions("finance:write")),
    db: AsyncSession = Depends(get_db),
) -> InvoiceRead:
    inv = await record_invoice_payment(db, current_user.organization_id, invoice_id, payload)
    return InvoiceRead.model_validate(inv)


@router.get("/expenses", response_model=list[ExpenseRead])
async def list_expenses(
    category: str | None = None,
    current_user: User = Depends(require_permissions("finance:read")),
    db: AsyncSession = Depends(get_db),
) -> list[ExpenseRead]:
    stmt = select(ExpenseRecord).where(
        ExpenseRecord.organization_id == current_user.organization_id
    )
    if category:
        stmt = stmt.where(ExpenseRecord.category == category)
    stmt = stmt.order_by(desc(ExpenseRecord.expense_date))
    rows = list((await db.execute(stmt)).scalars().all())
    return [ExpenseRead.model_validate(r) for r in rows]


@router.post("/expenses", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
async def create_expense_endpoint(
    payload: ExpenseCreate,
    current_user: User = Depends(require_permissions("finance:write")),
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    exp = await record_expense(db, current_user.organization_id, current_user.id, payload)
    return ExpenseRead.model_validate(exp)


@router.get("/ledger", response_model=list[FinancialLedgerRead])
async def list_ledger(
    current_user: User = Depends(require_permissions("finance:read")),
    db: AsyncSession = Depends(get_db),
) -> list[FinancialLedgerRead]:
    rows = list(
        (
            await db.execute(
                select(FinancialLedgerEntry)
                .where(FinancialLedgerEntry.organization_id == current_user.organization_id)
                .order_by(desc(FinancialLedgerEntry.occurred_at))
            )
        )
        .scalars()
        .all()
    )
    return [FinancialLedgerRead.model_validate(r) for r in rows]


@router.post("/settlements/{branch_id}", response_model=DailySettlementRead)
async def settle_branch_day(
    branch_id: str,
    settlement_date: date = Query(default_factory=date.today),
    current_user: User = Depends(require_permissions("finance:write")),
    db: AsyncSession = Depends(get_db),
) -> DailySettlementRead:
    ds = await generate_daily_settlement(
        db, current_user.organization_id, branch_id, settlement_date
    )
    return DailySettlementRead.model_validate(ds)


@router.get("/pnl", response_model=ProfitAndLossReport)
async def profit_and_loss_endpoint(
    branch_id: str | None = None,
    current_user: User = Depends(require_permissions("finance:read")),
    db: AsyncSession = Depends(get_db),
) -> ProfitAndLossReport:
    return await compute_profit_and_loss(db, current_user.organization_id, branch_id)
