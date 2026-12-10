"""Enterprise expansion ORM models: Gift Cards, Memberships, Audits, Franchises, Assets, Recalls."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class GiftCard(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Issued digital/physical store gift card with live balance."""

    __tablename__ = "gift_cards"
    __table_args__ = (
        UniqueConstraint("organization_id", "card_code", name="uq_gift_cards_org_code"),
    )

    card_code: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    customer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    initial_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)


class StoreAudit(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Store operations, safety, and compliance audit inspection record."""

    __tablename__ = "store_audits"

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    auditor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    audit_type: Mapped[str] = mapped_column(String(48), default="compliance", nullable=False)
    audit_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    score_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("100.00"), nullable=False
    )
    findings: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="completed", nullable=False)


class FranchiseAgreement(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Franchise partner contract, territory, and royalty terms."""

    __tablename__ = "franchise_agreements"

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    franchisee_name: Mapped[str] = mapped_column(String(160), nullable=False)
    territory: Mapped[str] = mapped_column(String(120), nullable=False)
    royalty_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("5.00"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RetailAsset(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """In-store physical equipment/asset and preventive maintenance tracker."""

    __tablename__ = "retail_assets"

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    asset_tag: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="pos_hardware", nullable=False)
    next_maintenance_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="operational", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class ProductRecall(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Quality control batch recall tracking affected units and containment status."""

    __tablename__ = "product_recalls"

    variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    batch_number: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    severity: Mapped[str] = mapped_column(String(24), default="high", nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    affected_units: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
