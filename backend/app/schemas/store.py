"""Pydantic schemas for regions, store branches, staff assignments, and branch comparisons."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RegionCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)
    country: str = Field(default="US", max_length=80)
    manager_user_id: str | None = None
    monthly_target_revenue: Decimal = Field(default=Decimal("0.00"), ge=0)


class RegionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    code: str
    name: str
    country: str
    manager_user_id: str | None
    monthly_target_revenue: Decimal
    is_active: bool
    created_at: datetime


class StoreBranchCreate(BaseModel):
    region_id: str | None = None
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    store_type: Literal["flagship", "standard", "express", "warehouse_outlet"] = "standard"
    address_line1: str = ""
    city: str = ""
    state: str = ""
    country: str = "US"
    postal_code: str = ""
    phone: str = ""
    email: str = ""
    tax_rate_pct: Decimal = Field(default=Decimal("8.250"), ge=0, le=50)
    operating_hours: dict[str, Any] = Field(default_factory=dict)
    floor_area_sqft: int = Field(default=2500, ge=100)


class StoreBranchUpdate(BaseModel):
    region_id: str | None = None
    name: str | None = Field(default=None, min_length=2, max_length=160)
    store_type: Literal["flagship", "standard", "express", "warehouse_outlet"] | None = None
    city: str | None = None
    state: str | None = None
    phone: str | None = None
    tax_rate_pct: Decimal | None = Field(default=None, ge=0, le=50)
    is_active: bool | None = None


class StoreBranchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    region_id: str | None
    code: str
    name: str
    store_type: str
    address_line1: str
    city: str
    state: str
    country: str
    postal_code: str
    phone: str
    email: str
    tax_rate_pct: Decimal
    operating_hours: dict[str, Any]
    floor_area_sqft: int
    is_active: bool
    created_at: datetime


class BranchStaffAssignRequest(BaseModel):
    user_id: str
    assignment_role: str = Field(default="associate", max_length=64)
    is_primary: bool = False


class BranchStaffAssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    branch_id: str
    user_id: str
    assignment_role: str
    is_primary: bool
    is_active: bool
    created_at: datetime


class BranchMetricSnapshotCreate(BaseModel):
    metric_date: date
    gross_revenue: Decimal = Field(ge=0)
    net_revenue: Decimal = Field(ge=0)
    transaction_count: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    footfall_count: int = Field(default=0, ge=0)
    operating_cost: Decimal = Field(default=Decimal("0.00"), ge=0)


class BranchComparisonRow(BaseModel):
    branch_id: str
    branch_code: str
    branch_name: str
    region_id: str | None
    store_type: str
    total_gross_revenue: Decimal
    total_net_revenue: Decimal
    total_transactions: int
    avg_basket_value: Decimal
    conversion_rate_pct: Decimal
    revenue_per_sqft: Decimal
