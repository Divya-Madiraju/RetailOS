"""ORM models for Marketing Campaigns, ML Forecasts, Competitor Prices, and Fraud Investigations."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class MarketingCampaign(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Promotional campaign tracking budget, targeted segment, and attributed sales."""

    __tablename__ = "marketing_campaigns"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    channel: Mapped[str] = mapped_column(String(40), default="email", nullable=False)
    target_segment: Mapped[str] = mapped_column(String(48), default="all", nullable=False)
    discount_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.00"), nullable=False
    )
    budget: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    attributed_revenue: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    conversions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    impressions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)


class CompetitorPriceSnapshot(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Permitted imported competitor price dataset for price positioning intelligence."""

    __tablename__ = "competitor_price_snapshots"

    variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    competitor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    competitor_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    observed_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)


class ForecastRun(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Stored demand forecasting model evaluation and predictions."""

    __tablename__ = "forecast_runs"

    scope_type: Mapped[str] = mapped_column(String(32), default="organization", nullable=False)
    scope_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    horizon_days: Mapped[int] = mapped_column(Integer, default=14, nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    mae: Mapped[Decimal] = mapped_column(Numeric(12, 4), default=Decimal("0.0000"), nullable=False)
    mape_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), default=Decimal("0.00"), nullable=False
    )
    predictions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class FraudInvestigation(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Persisted retail fraud risk alert and investigation record."""

    __tablename__ = "fraud_investigations"

    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", index=True, nullable=False)
    explanation_factors: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    investigated_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolution_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
