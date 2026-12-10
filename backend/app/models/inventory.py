"""Multi-warehouse inventory, batch expiry, transfers, and reconciliation ORM models."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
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


class Warehouse(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Physical storage facility or store backroom holding inventory."""

    __tablename__ = "warehouses"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_warehouses_org_code"),
    )

    branch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("store_branches.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    code: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    warehouse_type: Mapped[str] = mapped_column(
        String(32), default="store_backroom", nullable=False
    )
    address: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    capacity_units: Mapped[int] = mapped_column(Integer, default=100000, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class InventoryBalance(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Real-time SKU stock balance per warehouse."""

    __tablename__ = "inventory_balances"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "variant_id", name="uq_inv_balance_wh_variant"),
    )

    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    quantity_on_hand: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quantity_reserved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    overstock_threshold: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    avg_unit_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0.0000"), nullable=False
    )
    last_counted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def quantity_available(self) -> int:
        return max(0, self.quantity_on_hand - self.quantity_reserved)


class StockBatch(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Lot/batch record supporting FEFO expiry tracking."""

    __tablename__ = "stock_batches"

    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    batch_number: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, index=True, nullable=True)
    quantity_remaining: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0.0000"), nullable=False
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class StockMovement(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Immutable inventory ledger recording every stock delta."""

    __tablename__ = "stock_movements"

    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    movement_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), default=Decimal("0.0000"), nullable=False
    )
    reference_type: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    performed_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class StockTransfer(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Inter-warehouse or inter-branch stock transfer order."""

    __tablename__ = "stock_transfers"
    __table_args__ = (
        UniqueConstraint("organization_id", "transfer_number", name="uq_transfers_org_num"),
    )

    transfer_number: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    from_warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    to_warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True, nullable=False)
    requested_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    items: Mapped[list[StockTransferItem]] = relationship(
        "StockTransferItem", back_populates="transfer", cascade="all, delete-orphan"
    )


class StockTransferItem(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Line item inside a stock transfer order."""

    __tablename__ = "stock_transfer_items"

    transfer_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("stock_transfers.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    variant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_requested: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_received: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    transfer: Mapped[StockTransfer] = relationship("StockTransfer", back_populates="items")


class InventoryReconciliation(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Physical cycle-count reconciliation event."""

    __tablename__ = "inventory_reconciliations"

    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), default="completed", nullable=False)
    conducted_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    total_variance_units: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_variance_value: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    lines: Mapped[list[ReconciliationLine]] = relationship(
        "ReconciliationLine", back_populates="reconciliation", cascade="all, delete-orphan"
    )


class ReconciliationLine(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """SKU-level count line inside an inventory reconciliation."""

    __tablename__ = "reconciliation_lines"

    reconciliation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("inventory_reconciliations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    variant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=False
    )
    system_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    counted_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    variance_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    variance_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    reconciliation: Mapped[InventoryReconciliation] = relationship(
        "InventoryReconciliation", back_populates="lines"
    )
