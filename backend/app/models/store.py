"""Multi-store, regional hierarchy, staff assignment, and branch metrics ORM models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Region(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Geographic or operational retail region grouping multiple store branches."""

    __tablename__ = "regions"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_regions_org_code"),
    )

    code: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str] = mapped_column(String(80), default="US", nullable=False)
    manager_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    monthly_target_revenue: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    branches: Mapped[list[StoreBranch]] = relationship("StoreBranch", back_populates="region")


class StoreBranch(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Individual retail store branch or outlet."""

    __tablename__ = "store_branches"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_branches_org_code"),
    )

    region_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("regions.id", ondelete="SET NULL"), index=True, nullable=True
    )
    code: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    store_type: Mapped[str] = mapped_column(String(32), default="standard", nullable=False)
    address_line1: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    state: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    country: Mapped[str] = mapped_column(String(80), default="US", nullable=False)
    postal_code: Mapped[str] = mapped_column(String(24), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    tax_rate_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), default=Decimal("8.250"), nullable=False
    )
    operating_hours: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    floor_area_sqft: Mapped[int] = mapped_column(Integer, default=2500, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    region: Mapped[Region | None] = relationship("Region", back_populates="branches")
    staff_assignments: Mapped[list[BranchStaffAssignment]] = relationship(
        "BranchStaffAssignment", back_populates="branch", cascade="all, delete-orphan"
    )


class BranchStaffAssignment(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Assigns staff users to one or more retail branches."""

    __tablename__ = "branch_staff_assignments"
    __table_args__ = (
        UniqueConstraint("branch_id", "user_id", name="uq_branch_staff_pair"),
    )

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    assignment_role: Mapped[str] = mapped_column(String(64), default="associate", nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    branch: Mapped[StoreBranch] = relationship("StoreBranch", back_populates="staff_assignments")


class BranchMetricSnapshot(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Daily branch KPI snapshot for historical comparison and regional rollups."""

    __tablename__ = "branch_metric_snapshots"
    __table_args__ = (
        UniqueConstraint("branch_id", "metric_date", name="uq_branch_metric_date"),
    )

    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    metric_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    gross_revenue: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    net_revenue: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    transaction_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    units_sold: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    footfall_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    operating_cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
