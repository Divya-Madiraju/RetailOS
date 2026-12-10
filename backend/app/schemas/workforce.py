"""Pydantic schemas for employee profiles, shifts, attendance, leave, and payroll."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EmployeeProfileCreate(BaseModel):
    user_id: str
    branch_id: str | None = None
    employee_code: str = Field(min_length=2, max_length=32)
    job_title: str = Field(min_length=2, max_length=100)
    department: str = "retail_ops"
    employment_type: Literal["full_time", "part_time", "contractor"] = "full_time"
    hourly_rate: Decimal = Field(default=Decimal("20.00"), gt=0)
    base_salary: Decimal = Field(default=Decimal("0.00"), ge=0)
    hire_date: date | None = None


class EmployeeProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    user_id: str
    branch_id: str | None
    employee_code: str
    job_title: str
    department: str
    employment_type: str
    hourly_rate: Decimal
    base_salary: Decimal
    hire_date: date
    status: str
    created_at: datetime


class ShiftScheduleCreate(BaseModel):
    employee_id: str
    branch_id: str
    shift_date: date
    start_time: time
    end_time: time
    role_on_shift: str = "cashier"


class ShiftScheduleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    employee_id: str
    branch_id: str
    shift_date: date
    start_time: time
    end_time: time
    role_on_shift: str
    status: str


class AttendanceClockInRequest(BaseModel):
    employee_id: str
    branch_id: str


class AttendanceClockOutRequest(BaseModel):
    worked_minutes_override: int | None = Field(default=None, ge=1)


class AttendanceRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    employee_id: str
    branch_id: str
    clock_in_at: datetime
    clock_out_at: datetime | None
    worked_minutes: int
    status: str


class LeaveRequestCreate(BaseModel):
    employee_id: str
    leave_type: Literal["annual", "sick", "personal", "unpaid"] = "annual"
    start_date: date
    end_date: date
    reason: str = ""


class LeaveRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    employee_id: str
    leave_type: str
    start_date: date
    end_date: date
    status: str
    reason: str
    created_at: datetime


class PayrollGenerateRequest(BaseModel):
    employee_id: str
    period_start: date
    period_end: date
    tax_deduction_pct: Decimal = Field(default=Decimal("15.00"), ge=0, le=50)


class PayrollRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    employee_id: str
    period_start: date
    period_end: date
    regular_hours: Decimal
    overtime_hours: Decimal
    gross_pay: Decimal
    deductions: Decimal
    net_pay: Decimal
    status: str
    created_at: datetime
