"""Point-of-Sale (POS) registers, shift sessions, orders, line items, and payments."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class CashRegister(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Physical or mobile POS terminal bound to a store branch and fulfillment warehouse."""

    __tablename__ = "cash_registers"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_registers_org_code"),
    )

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RegisterSession(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Cashier shift session tracking opening float, tender totals, and daily closing."""

    __tablename__ = "register_sessions"

    register_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("cash_registers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    cashier_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), default="open", index=True, nullable=False)
    opening_float: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    total_cash_sales: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    total_card_sales: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    total_digital_sales: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    total_refunds: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    expected_cash: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    actual_counted_cash: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    variance: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closing_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class POSOrder(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Point-of-Sale checkout, held cart, or completed retail receipt."""

    __tablename__ = "pos_orders"
    __table_args__ = (
        UniqueConstraint("organization_id", "order_number", name="uq_pos_orders_org_num"),
    )

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    register_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cash_registers.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    register_session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("register_sessions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    cashier_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    customer_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    order_number: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    receipt_number: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    receipt_signature: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="completed", index=True, nullable=False
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    discount_total: Mapped[Decimal] = mapped_column(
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
    change_due: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    items: Mapped[list[POSOrderItem]] = relationship(
        "POSOrderItem", back_populates="order", cascade="all, delete-orphan"
    )
    payments: Mapped[list[POSPayment]] = relationship(
        "POSPayment", back_populates="order", cascade="all, delete-orphan"
    )


class POSOrderItem(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Line item sold or held inside a POS order."""

    __tablename__ = "pos_order_items"

    order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pos_orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=False
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    tax_rate_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), default=Decimal("0.000"), nullable=False
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    refunded_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    order: Mapped[POSOrder] = relationship("POSOrder", back_populates="items")


class POSPayment(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Tender payment or refund record linked to a POS order."""

    __tablename__ = "pos_payments"

    order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pos_orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reference_code: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="captured", nullable=False)

    order: Mapped[POSOrder] = relationship("POSOrder", back_populates="payments")
