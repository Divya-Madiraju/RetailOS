"""Pydantic schemas for invoices, expenses, cash flow, P&L statements, and settlements."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class InvoiceCreate(BaseModel):
    branch_id: str | None = None
    customer_id: str | None = None
    order_id: str | None = None
    subtotal: Decimal = Field(ge=0)
    tax_total: Decimal = Field(default=Decimal("0.00"), ge=0)
    due_date: date | None = None
    notes: str = ""


class InvoicePaymentInput(BaseModel):
    amount: Decimal = Field(gt=0)


class InvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    invoice_number: str
    branch_id: str | None
    customer_id: str | None
    order_id: str | None
    status: str
    subtotal: Decimal
    tax_total: Decimal
    grand_total: Decimal
    amount_paid: Decimal
    due_date: date | None
    issued_at: datetime
    notes: str


class ExpenseCreate(BaseModel):
    branch_id: str | None = None
    category: Literal[
        "rent", "utilities", "payroll", "marketing", "shrinkage", "logistics", "misc"
    ]
    vendor_name: str = ""
    amount: Decimal = Field(gt=0)
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    expense_date: date | None = None
    description: str = ""


class ExpenseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    branch_id: str | None
    category: str
    vendor_name: str
    amount: Decimal
    tax_amount: Decimal
    expense_date: date
    description: str
    created_at: datetime


class FinancialLedgerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    branch_id: str | None
    entry_type: str
    direction: str
    amount: Decimal
    reference_type: str
    reference_id: str | None
    occurred_at: datetime
    description: str


class DailySettlementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    branch_id: str
    settlement_date: date
    gross_sales: Decimal
    refunds_total: Decimal
    tax_collected: Decimal
    expenses_total: Decimal
    net_settlement: Decimal
    status: str


class ProfitAndLossReport(BaseModel):
    gross_sales_revenue: Decimal
    refunds_and_returns: Decimal
    net_revenue: Decimal
    estimated_cogs: Decimal
    gross_profit: Decimal
    gross_margin_pct: Decimal
    operating_expenses: Decimal
    expenses_by_category: dict[str, Decimal]
    net_operating_income: Decimal
    tax_collected: Decimal
    tax_paid_on_expenses: Decimal
    net_tax_liability: Decimal
