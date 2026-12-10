"""Pydantic schemas for BI analytics, ML forecasting, pricing, fraud, and campaigns."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CampaignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    channel: str = "email"
    target_segment: str = "all"
    discount_pct: Decimal = Field(default=Decimal("0.00"), ge=0, le=90)
    budget: Decimal = Field(default=Decimal("0.00"), ge=0)
    attributed_revenue: Decimal = Field(default=Decimal("0.00"), ge=0)
    conversions_count: int = Field(default=0, ge=0)
    impressions_count: int = Field(default=0, ge=0)
    start_date: date | None = None
    end_date: date | None = None


class CampaignRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    channel: str
    target_segment: str
    discount_pct: Decimal
    budget: Decimal
    attributed_revenue: Decimal
    conversions_count: int
    impressions_count: int
    roi_pct: float = 0.0
    status: str


class CompetitorPriceCreate(BaseModel):
    variant_id: str
    competitor_name: str = Field(min_length=2, max_length=120)
    competitor_price: Decimal = Field(gt=0)
    observed_date: date | None = None


class PricingSimulationRequest(BaseModel):
    variant_id: str
    baseline_units: float = Field(default=100.0, gt=0)
    elasticity: float = Field(default=-1.35, lt=0, ge=-5.0)


class FraudInvestigationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    entity_type: str
    entity_id: str
    risk_score: int
    severity: str
    status: str
    explanation_factors: list[str]
    resolution_notes: str
    created_at: datetime


class FraudResolveRequest(BaseModel):
    status: str = Field(pattern="^(investigating|confirmed_fraud|false_positive)$")
    resolution_notes: str = ""
