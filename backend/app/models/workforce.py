"""Employee profile, shift schedules, attendance, leave requests, and payroll ORM models."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class EmployeeProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """HR and operational profile linked to a RetailOS user account."""

    __tablename__ = "employee_profiles"
    __table_args__ = (
        UniqueConstraint("organization_id", "employee_code", name="uq_employees_org_code"),
    )

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    branch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("store_branches.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    employee_code: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    job_title: Mapped[str] = mapped_column(String(100), nullable=False)
    department: Mapped[str] = mapped_column(String(80), default="retail_ops", nullable=False)
    employment_type: Mapped[str] = mapped_column(
        String(32), default="full_time", nullable=False
    )
    hourly_rate: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("20.00"), nullable=False
    )
    base_salary: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    hire_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)


class ShiftSchedule(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Planned retail store shift assignment."""

    __tablename__ = "shift_schedules"

    employee_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("employee_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    shift_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    role_on_shift: Mapped[str] = mapped_column(String(64), default="cashier", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="scheduled", nullable=False)


class AttendanceRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Actual clock-in and clock-out timesheet entry."""

    __tablename__ = "attendance_records"

    employee_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("employee_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("store_branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    clock_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    clock_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    worked_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="clocked_in", nullable=False)


class LeaveRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Employee time-off / leave request with approval workflow."""

    __tablename__ = "leave_requests"

    employee_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("employee_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    leave_type: Mapped[str] = mapped_column(String(32), default="annual", nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True, nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)


class PayrollRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Generated payroll statement for an employee over a pay period."""

    __tablename__ = "payroll_records"

    employee_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("employee_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    regular_hours: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), default=Decimal("0.00"), nullable=False
    )
    overtime_hours: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), default=Decimal("0.00"), nullable=False
    )
    gross_pay: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    deductions: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    net_pay: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
