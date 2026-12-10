"""Integration tests for workforce profiles, shifts, attendance, leave, and payroll."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_workforce_shifts_attendance_leave_and_payroll(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "wf-retail")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    user_id = reg["user"]["id"]

    br = (
        await client.post(
            "/api/v1/stores/branches",
            headers=headers,
            json={"code": "WF-01", "name": "Central Store"},
        )
    ).json()

    emp_resp = await client.post(
        "/api/v1/workforce/employees",
        headers=headers,
        json={
            "user_id": user_id,
            "branch_id": br["id"],
            "employee_code": "EMP-001",
            "job_title": "Store Lead",
            "hourly_rate": "30.00",
        },
    )
    assert emp_resp.status_code == 201
    emp_id = emp_resp.json()["id"]

    shift_resp = await client.post(
        "/api/v1/workforce/shifts",
        headers=headers,
        json={
            "employee_id": emp_id,
            "branch_id": br["id"],
            "shift_date": date.today().isoformat(),
            "start_time": "09:00:00",
            "end_time": "17:00:00",
            "role_on_shift": "lead",
        },
    )
    assert shift_resp.status_code == 201

    ci = await client.post(
        "/api/v1/workforce/attendance/clock-in",
        headers=headers,
        json={"employee_id": emp_id, "branch_id": br["id"]},
    )
    assert ci.status_code == 201
    att_id = ci.json()["id"]

    # Clock out with 45 hours (2700 mins) -> 40 regular + 5 overtime
    co = await client.post(
        f"/api/v1/workforce/attendance/{att_id}/clock-out",
        headers=headers,
        json={"worked_minutes_override": 2700},
    )
    assert co.status_code == 200
    assert co.json()["worked_minutes"] == 2700

    # Leave request & approval
    lv = await client.post(
        "/api/v1/workforce/leave",
        headers=headers,
        json={
            "employee_id": emp_id,
            "leave_type": "annual",
            "start_date": (date.today() + timedelta(days=5)).isoformat(),
            "end_date": (date.today() + timedelta(days=7)).isoformat(),
            "reason": "Family trip",
        },
    )
    assert lv.status_code == 201
    dec = await client.post(
        f"/api/v1/workforce/leave/{lv.json()['id']}/decision",
        headers=headers,
        params={"approve": True},
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "approved"

    # Payroll: 40*30 + 5*30*1.5 = 1200 + 225 = 1425.00 gross, 10% deduction = 1282.50 net
    pay = await client.post(
        "/api/v1/workforce/payroll/generate",
        headers=headers,
        json={
            "employee_id": emp_id,
            "period_start": (date.today() - timedelta(days=7)).isoformat(),
            "period_end": date.today().isoformat(),
            "tax_deduction_pct": "10.00",
        },
    )
    assert pay.status_code == 201
    assert pay.json()["gross_pay"] == "1425.00"
    assert pay.json()["net_pay"] == "1282.50"
