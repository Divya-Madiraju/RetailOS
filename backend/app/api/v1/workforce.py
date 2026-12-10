"""Workforce endpoints: employees, shift schedules, attendance, leave requests, and payroll."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.core.database import get_db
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
    AttendanceRecordRead,
    EmployeeProfileCreate,
    EmployeeProfileRead,
    LeaveRequestCreate,
    LeaveRequestRead,
    PayrollGenerateRequest,
    PayrollRecordRead,
    ShiftScheduleCreate,
    ShiftScheduleRead,
)
from app.services.workforce_service import (
    clock_in,
    clock_out,
    create_employee,
    create_leave_request,
    create_shift,
    decide_leave_request,
    generate_payroll,
)

router = APIRouter(prefix="/workforce", tags=["workforce"])


@router.get("/employees", response_model=list[EmployeeProfileRead])
async def list_employees(
    current_user: User = Depends(require_permissions("workforce:read")),
    db: AsyncSession = Depends(get_db),
) -> list[EmployeeProfileRead]:
    rows = list(
        (
            await db.execute(
                select(EmployeeProfile)
                .where(EmployeeProfile.organization_id == current_user.organization_id)
                .order_by(EmployeeProfile.employee_code)
            )
        )
        .scalars()
        .all()
    )
    return [EmployeeProfileRead.model_validate(r) for r in rows]


@router.post(
    "/employees", response_model=EmployeeProfileRead, status_code=status.HTTP_201_CREATED
)
async def create_employee_endpoint(
    payload: EmployeeProfileCreate,
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> EmployeeProfileRead:
    emp = await create_employee(db, current_user.organization_id, payload)
    return EmployeeProfileRead.model_validate(emp)


@router.post("/shifts", response_model=ShiftScheduleRead, status_code=status.HTTP_201_CREATED)
async def create_shift_endpoint(
    payload: ShiftScheduleCreate,
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> ShiftScheduleRead:
    shift = await create_shift(db, current_user.organization_id, payload)
    return ShiftScheduleRead.model_validate(shift)


@router.get("/shifts", response_model=list[ShiftScheduleRead])
async def list_shifts(
    branch_id: str | None = None,
    current_user: User = Depends(require_permissions("workforce:read")),
    db: AsyncSession = Depends(get_db),
) -> list[ShiftScheduleRead]:
    stmt = select(ShiftSchedule).where(
        ShiftSchedule.organization_id == current_user.organization_id
    )
    if branch_id:
        stmt = stmt.where(ShiftSchedule.branch_id == branch_id)
    stmt = stmt.order_by(ShiftSchedule.shift_date.desc())
    rows = list((await db.execute(stmt)).scalars().all())
    return [ShiftScheduleRead.model_validate(r) for r in rows]


@router.post(
    "/attendance/clock-in",
    response_model=AttendanceRecordRead,
    status_code=status.HTTP_201_CREATED,
)
async def clock_in_endpoint(
    payload: AttendanceClockInRequest,
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> AttendanceRecordRead:
    rec = await clock_in(db, current_user.organization_id, payload)
    return AttendanceRecordRead.model_validate(rec)


@router.post("/attendance/{attendance_id}/clock-out", response_model=AttendanceRecordRead)
async def clock_out_endpoint(
    attendance_id: str,
    payload: AttendanceClockOutRequest,
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> AttendanceRecordRead:
    rec = await clock_out(db, current_user.organization_id, attendance_id, payload)
    return AttendanceRecordRead.model_validate(rec)


@router.get("/attendance", response_model=list[AttendanceRecordRead])
async def list_attendance(
    current_user: User = Depends(require_permissions("workforce:read")),
    db: AsyncSession = Depends(get_db),
) -> list[AttendanceRecordRead]:
    rows = list(
        (
            await db.execute(
                select(AttendanceRecord)
                .where(AttendanceRecord.organization_id == current_user.organization_id)
                .order_by(desc(AttendanceRecord.clock_in_at))
            )
        )
        .scalars()
        .all()
    )
    return [AttendanceRecordRead.model_validate(r) for r in rows]


@router.post("/leave", response_model=LeaveRequestRead, status_code=status.HTTP_201_CREATED)
async def create_leave_endpoint(
    payload: LeaveRequestCreate,
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> LeaveRequestRead:
    lr = await create_leave_request(db, current_user.organization_id, payload)
    return LeaveRequestRead.model_validate(lr)


@router.post("/leave/{leave_id}/decision", response_model=LeaveRequestRead)
async def decide_leave_endpoint(
    leave_id: str,
    approve: bool = Query(default=True),
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> LeaveRequestRead:
    lr = await decide_leave_request(
        db, current_user.organization_id, current_user.id, leave_id, approve=approve
    )
    return LeaveRequestRead.model_validate(lr)


@router.get("/leave", response_model=list[LeaveRequestRead])
async def list_leave_requests(
    current_user: User = Depends(require_permissions("workforce:read")),
    db: AsyncSession = Depends(get_db),
) -> list[LeaveRequestRead]:
    rows = list(
        (
            await db.execute(
                select(LeaveRequest)
                .where(LeaveRequest.organization_id == current_user.organization_id)
                .order_by(desc(LeaveRequest.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [LeaveRequestRead.model_validate(r) for r in rows]


@router.post(
    "/payroll/generate",
    response_model=PayrollRecordRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_payroll_endpoint(
    payload: PayrollGenerateRequest,
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> PayrollRecordRead:
    rec = await generate_payroll(db, current_user.organization_id, payload)
    return PayrollRecordRead.model_validate(rec)


@router.get("/payroll", response_model=list[PayrollRecordRead])
async def list_payroll(
    current_user: User = Depends(require_permissions("workforce:read")),
    db: AsyncSession = Depends(get_db),
) -> list[PayrollRecordRead]:
    rows = list(
        (
            await db.execute(
                select(PayrollRecord)
                .where(PayrollRecord.organization_id == current_user.organization_id)
                .order_by(desc(PayrollRecord.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [PayrollRecordRead.model_validate(r) for r in rows]
