"""Omnichannel sales orders, order items, return requests, and refund inspection ORM models."""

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


class SalesOrder(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Omnichannel B2C/B2B sales order managed outside or alongside POS lanes."""

    __tablename__ = "sales_orders"
    __table_args__ = (
        UniqueConstraint("organization_id", "order_number", name="uq_sales_orders_org_num"),
    )

    order_number: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    customer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), index=True, nullable=True
    )
    salesperson_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    channel: Mapped[str] = mapped_column(String(32), default="in_store", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="confirmed", index=True, nullable=False)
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
    ordered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    items: Mapped[list[SalesOrderItem]] = relationship(
        "SalesOrderItem", back_populates="order", cascade="all, delete-orphan"
    )


class SalesOrderItem(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Line item belonging to a SalesOrder."""

    __tablename__ = "sales_order_items"

    order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sales_orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=False
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    order: Mapped[SalesOrder] = relationship("SalesOrder", back_populates="items")


class ReturnRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Customer return / exchange workflow with inspection, approval, and anomaly flagging."""

    __tablename__ = "return_requests"
    __table_args__ = (
        UniqueConstraint("organization_id", "return_number", name="uq_returns_org_num"),
    )

    return_number: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), default="pos_order", nullable=False)
    source_order_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), index=True, nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), default="requested", index=True, nullable=False)
    reason_category: Mapped[str] = mapped_column(String(48), nullable=False)
    resolution_type: Mapped[str] = mapped_column(String(24), default="refund", nullable=False)
    refund_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    is_suspicious: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    suspicious_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    items: Mapped[list[ReturnRequestItem]] = relationship(
        "ReturnRequestItem", back_populates="return_request", cascade="all, delete-orphan"
    )


class ReturnRequestItem(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Item-level return condition inspection and restock disposition."""

    __tablename__ = "return_request_items"

    return_request_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("return_requests.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    variant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    condition: Mapped[str] = mapped_column(String(32), default="opened_good", nullable=False)
    restockable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    refund_unit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    return_request: Mapped[ReturnRequest] = relationship("ReturnRequest", back_populates="items")
