"""Billing, invoices, expenses, cash flow ledger, and daily settlements ORM models."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Invoice(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Customer or B2B billing invoice."""

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("organization_id", "invoice_number", name="uq_invoices_org_num"),
    )

    invoice_number: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    branch_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="SET NULL"), index=True, nullable=True
    )
    customer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), index=True, nullable=True
    )
    order_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="issued", index=True, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    tax_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    grand_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class ExpenseRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Operational retail store or corporate expense entry."""

    __tablename__ = "expense_records"

    branch_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="SET NULL"), index=True, nullable=True
    )
    category: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    vendor_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    expense_date: Mapped[date] = mapped_column(Date, default=date.today, index=True, nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)


class FinancialLedgerEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Double-classification cash flow and financial audit ledger entry."""

    __tablename__ = "financial_ledger_entries"

    branch_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="SET NULL"), index=True, nullable=True
    )
    entry_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reference_type: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False
    )
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)


class DailySettlement(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """End-of-day branch financial settlement snapshot."""

    __tablename__ = "daily_settlements"
    __table_args__ = (
        UniqueConstraint("branch_id", "settlement_date", name="uq_daily_settlement_branch_date"),
    )

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    settlement_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    gross_sales: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    refunds_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    tax_collected: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    expenses_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    net_settlement: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), default="settled", nullable=False)
