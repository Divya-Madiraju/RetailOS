"""Pydantic schemas for CRM customers, loyalty programs, points ledger, and feedback."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CustomerCreate(BaseModel):
    customer_code: str | None = Field(default=None, max_length=48)
    full_name: str = Field(min_length=2, max_length=160)
    email: str = ""
    phone: str = ""
    preferences: dict[str, Any] = Field(default_factory=dict)


class CustomerUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    email: str | None = None
    phone: str | None = None
    segment_tag: str | None = None
    preferences: dict[str, Any] | None = None


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    customer_code: str
    full_name: str
    email: str
    phone: str
    loyalty_tier: str
    loyalty_points_balance: int
    lifetime_spend: Decimal
    order_count: int
    last_purchase_at: datetime | None
    segment_tag: str
    preferences: dict[str, Any]
    is_active: bool
    created_at: datetime


class LoyaltyProgramUpsert(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    points_per_currency_unit: Decimal = Field(default=Decimal("1.00"), ge=0)
    currency_per_point_redeem: Decimal = Field(default=Decimal("0.0100"), gt=0)
    tier_thresholds: dict[str, int] = Field(
        default_factory=lambda: {"bronze": 0, "silver": 500, "gold": 2000, "platinum": 5000}
    )


class LoyaltyProgramRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    name: str
    points_per_currency_unit: Decimal
    currency_per_point_redeem: Decimal
    tier_thresholds: dict[str, int]
    is_active: bool


class LoyaltyPointsAdjustRequest(BaseModel):
    points_delta: int = Field(ne=0)
    transaction_type: Literal["earn", "redeem", "adjust", "expire"] = "adjust"
    reference_id: str | None = None
    notes: str = ""


class LoyaltyPointLedgerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    points_delta: int
    balance_after: int
    transaction_type: str
    reference_id: str | None
    notes: str
    created_at: datetime


class CustomerFeedbackCreate(BaseModel):
    branch_id: str | None = None
    order_id: str | None = None
    rating: int = Field(ge=1, le=5)
    channel: str = "in_store"
    category: str = "general"
    comment: str = ""


class CustomerFeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    branch_id: str | None
    order_id: str | None
    rating: int
    channel: str
    category: str
    comment: str
    sentiment_label: str
    created_at: datetime


class CustomerAnalyticsSummary(BaseModel):
    total_customers: int
    repeat_customers: int
    repeat_purchase_rate_pct: Decimal
    average_lifetime_value: Decimal
    tier_distribution: dict[str, int]
    segment_distribution: dict[str, int]
