"""Workforce operations: employees, shifts, attendance tracking, leave, and payroll."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.identity import User
from app.models.workforce import (
    AttendanceRecord,
    EmployeeProfile,
    LeaveRequest,
    PayrollRecord,
    ShiftSchedule,
)
from app.schemas.workforce import (
    AttendanceClockInRequest,
    AttendanceClockOutRequest,
    EmployeeProfileCreate,
    LeaveRequestCreate,
    PayrollGenerateRequest,
    ShiftScheduleCreate,
)


async def create_employee(
    db: AsyncSession, org_id: str, payload: EmployeeProfileCreate
) -> EmployeeProfile:
    user = (
        await db.execute(
            select(User).where(User.id == payload.user_id, User.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not user:
        raise NotFoundError("User not found in organization.")

    dup = (
        await db.execute(
            select(EmployeeProfile).where(
                (EmployeeProfile.user_id == payload.user_id)
                | (
                    (EmployeeProfile.organization_id == org_id)
                    & (EmployeeProfile.employee_code == payload.employee_code.upper())
                )
            )
        )
    ).scalar_one_or_none()
    if dup:
        raise ConflictError("Employee profile or employee code already exists.")

    emp = EmployeeProfile(
        organization_id=org_id,
        user_id=payload.user_id,
        branch_id=payload.branch_id,
        employee_code=payload.employee_code.upper(),
        job_title=payload.job_title,
        department=payload.department,
        employment_type=payload.employment_type,
        hourly_rate=payload.hourly_rate,
        base_salary=payload.base_salary,
        hire_date=payload.hire_date or datetime.now(UTC).date(),
    )
    db.add(emp)
    await db.flush()
    return emp


async def get_employee_or_404(
    db: AsyncSession, org_id: str, employee_id: str
) -> EmployeeProfile:
    emp = (
        await db.execute(
            select(EmployeeProfile).where(
                EmployeeProfile.id == employee_id,
                EmployeeProfile.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not emp:
        raise NotFoundError("Employee profile not found.")
    return emp


async def create_shift(
    db: AsyncSession, org_id: str, payload: ShiftScheduleCreate
) -> ShiftSchedule:
    await get_employee_or_404(db, org_id, payload.employee_id)
    if payload.end_time <= payload.start_time:
        raise ValidationError("Shift end_time must be after start_time.")
    shift = ShiftSchedule(organization_id=org_id, **payload.model_dump())
    db.add(shift)
    await db.flush()
    return shift


async def clock_in(
    db: AsyncSession, org_id: str, payload: AttendanceClockInRequest
) -> AttendanceRecord:
    await get_employee_or_404(db, org_id, payload.employee_id)
    active = (
        await db.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.employee_id == payload.employee_id,
                AttendanceRecord.status == "clocked_in",
            )
        )
    ).scalar_one_or_none()
    if active:
        raise ConflictError("Employee is already clocked in.")

    rec = AttendanceRecord(
        organization_id=org_id,
        employee_id=payload.employee_id,
        branch_id=payload.branch_id,
    )
    db.add(rec)
    await db.flush()
    return rec


async def clock_out(
    db: AsyncSession,
    org_id: str,
    attendance_id: str,
    payload: AttendanceClockOutRequest,
) -> AttendanceRecord:
    rec = (
        await db.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.id == attendance_id,
                AttendanceRecord.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not rec:
        raise NotFoundError("Attendance record not found.")
    if rec.status != "clocked_in":
        raise ValidationError("Attendance record is already clocked out.")

    now = datetime.now(UTC)
    clock_in_at = rec.clock_in_at
    if clock_in_at.tzinfo is None:
        clock_in_at = clock_in_at.replace(tzinfo=UTC)
    elapsed_mins = max(1, int((now - clock_in_at).total_seconds() // 60))
    rec.clock_out_at = now
    rec.worked_minutes = (
        payload.worked_minutes_override
        if payload.worked_minutes_override is not None
        else elapsed_mins
    )
    rec.status = "completed"
    await db.flush()
    return rec


async def create_leave_request(
    db: AsyncSession, org_id: str, payload: LeaveRequestCreate
) -> LeaveRequest:
    await get_employee_or_404(db, org_id, payload.employee_id)
    if payload.end_date < payload.start_date:
        raise ValidationError("Leave end_date cannot be before start_date.")
    lr = LeaveRequest(organization_id=org_id, **payload.model_dump())
    db.add(lr)
    await db.flush()
    return lr


async def decide_leave_request(
    db: AsyncSession, org_id: str, actor_id: str, leave_id: str, approve: bool
) -> LeaveRequest:
    lr = (
        await db.execute(
            select(LeaveRequest).where(
                LeaveRequest.id == leave_id,
                LeaveRequest.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not lr:
        raise NotFoundError("Leave request not found.")
    if lr.status != "pending":
        raise ValidationError("Leave request has already been decided.")
    lr.status = "approved" if approve else "rejected"
    lr.approved_by_user_id = actor_id
    await db.flush()
    return lr


async def generate_payroll(
    db: AsyncSession, org_id: str, payload: PayrollGenerateRequest
) -> PayrollRecord:
    emp = await get_employee_or_404(db, org_id, payload.employee_id)
    if payload.period_end < payload.period_start:
        raise ValidationError("Payroll period_end must be >= period_start.")

    records = list(
        (
            await db.execute(
                select(AttendanceRecord).where(
                    AttendanceRecord.organization_id == org_id,
                    AttendanceRecord.employee_id == emp.id,
                    AttendanceRecord.status == "completed",
                )
            )
        )
        .scalars()
        .all()
    )
    total_minutes = sum(
        r.worked_minutes
        for r in records
        if payload.period_start <= r.clock_in_at.date() <= payload.period_end
    )
    total_hours = (Decimal(total_minutes) / Decimal("60")).quantize(Decimal("0.01"))
    regular_hours = min(total_hours, Decimal("40.00"))
    overtime_hours = max(Decimal("0.00"), total_hours - Decimal("40.00"))
    gross_pay = (
        (regular_hours * emp.hourly_rate)
        + (overtime_hours * emp.hourly_rate * Decimal("1.5"))
    ).quantize(Decimal("0.01"))
    deductions = (gross_pay * payload.tax_deduction_pct / Decimal("100")).quantize(
        Decimal("0.01")
    )
    net_pay = (gross_pay - deductions).quantize(Decimal("0.01"))

    payroll = PayrollRecord(
        organization_id=org_id,
        employee_id=emp.id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        regular_hours=regular_hours,
        overtime_hours=overtime_hours,
        gross_pay=gross_pay,
        deductions=deductions,
        net_pay=net_pay,
        status="approved",
    )
    db.add(payroll)
    await db.flush()
    return payroll
