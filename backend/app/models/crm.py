"""Customer Relationship Management (CRM), loyalty programs, reward points, and feedback ORM."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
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


class Customer(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Registered retail customer profile with loyalty balance and lifetime value metrics."""

    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("organization_id", "customer_code", name="uq_customers_org_code"),
    )

    customer_code: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), default="", index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="", index=True, nullable=False)
    loyalty_tier: Mapped[str] = mapped_column(String(32), default="bronze", nullable=False)
    loyalty_points_balance: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lifetime_spend: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_purchase_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    segment_tag: Mapped[str] = mapped_column(String(48), default="new", index=True, nullable=False)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LoyaltyProgram(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Organization-level loyalty earning, redemption, and tier configuration."""

    __tablename__ = "loyalty_programs"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    points_per_currency_unit: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), default=Decimal("1.00"), nullable=False
    )
    currency_per_point_redeem: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), default=Decimal("0.0100"), nullable=False
    )
    tier_thresholds: Mapped[dict[str, int]] = mapped_column(
        JSON,
        default=lambda: {"bronze": 0, "silver": 500, "gold": 2000, "platinum": 5000},
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LoyaltyPointLedger(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Immutable reward points earn/redeem/adjust transaction ledger."""

    __tablename__ = "loyalty_point_ledgers"

    customer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(24), nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str] = mapped_column(String(255), default="", nullable=False)


class CustomerFeedback(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Customer satisfaction rating, review text, and sentiment tag."""

    __tablename__ = "customer_feedbacks"

    customer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="CASCADE"), index=True, nullable=False
    )
    branch_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="SET NULL"), nullable=True
    )
    order_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="in_store", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sentiment_label: Mapped[str] = mapped_column(String(24), default="neutral", nullable=False)
