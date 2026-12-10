"""Automation rules, execution logs, approval workflows, and notification center endpoints."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.automation.engine import decide_approval_task, evaluate_automation_rules
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.models.automation import (
    ApprovalTask,
    AutomationExecutionLog,
    AutomationRule,
    RetailNotification,
)
from app.models.identity import User

router = APIRouter(prefix="/automation", tags=["automation"])


class AutomationRuleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    trigger_type: Literal["low_stock", "expiring_batch", "po_overdue", "high_value_refund"]
    condition_config: dict[str, Any] = Field(default_factory=dict)
    action_type: Literal["notify", "create_approval", "auto_draft_po"] = "notify"
    requires_approval: bool = False


class AutomationRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    trigger_type: str
    condition_config: dict[str, Any]
    action_type: str
    requires_approval: bool
    is_active: bool


class ApprovalTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    action_type: str
    title: str
    status: str
    context: dict[str, Any]
    decision_notes: str


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    severity: str
    category: str
    title: str
    message: str
    is_read: bool


@router.get("/rules", response_model=list[AutomationRuleRead])
async def list_rules(
    current_user: User = Depends(require_permissions("automation:manage")),
    db: AsyncSession = Depends(get_db),
) -> list[AutomationRuleRead]:
    rows = list(
        (
            await db.execute(
                select(AutomationRule)
                .where(AutomationRule.organization_id == current_user.organization_id)
                .order_by(desc(AutomationRule.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [AutomationRuleRead.model_validate(r) for r in rows]


@router.post("/rules", response_model=AutomationRuleRead, status_code=status.HTTP_201_CREATED)
async def create_rule(
    payload: AutomationRuleCreate,
    current_user: User = Depends(require_permissions("automation:manage")),
    db: AsyncSession = Depends(get_db),
) -> AutomationRuleRead:
    rule = AutomationRule(organization_id=current_user.organization_id, **payload.model_dump())
    db.add(rule)
    await db.flush()
    return AutomationRuleRead.model_validate(rule)


@router.post("/evaluate")
async def trigger_rule_evaluation(
    current_user: User = Depends(require_permissions("automation:manage")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await evaluate_automation_rules(db, current_user.organization_id, current_user.id)


@router.get("/executions")
async def list_execution_logs(
    current_user: User = Depends(require_permissions("automation:manage")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = list(
        (
            await db.execute(
                select(AutomationExecutionLog)
                .where(AutomationExecutionLog.organization_id == current_user.organization_id)
                .order_by(desc(AutomationExecutionLog.executed_at))
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "rule_id": r.rule_id,
            "status": r.status,
            "summary": r.summary,
            "executed_at": r.executed_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/approvals", response_model=list[ApprovalTaskRead])
async def list_approvals(
    current_user: User = Depends(require_permissions("automation:manage")),
    db: AsyncSession = Depends(get_db),
) -> list[ApprovalTaskRead]:
    rows = list(
        (
            await db.execute(
                select(ApprovalTask)
                .where(ApprovalTask.organization_id == current_user.organization_id)
                .order_by(desc(ApprovalTask.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [ApprovalTaskRead.model_validate(r) for r in rows]


@router.post("/approvals/{task_id}/decision", response_model=ApprovalTaskRead)
async def decide_approval(
    task_id: str,
    approve: bool = Query(default=True),
    notes: str = "",
    current_user: User = Depends(require_permissions("automation:manage")),
    db: AsyncSession = Depends(get_db),
) -> ApprovalTaskRead:
    task = await decide_approval_task(
        db, current_user.organization_id, current_user.id, task_id, approve=approve, notes=notes
    )
    return ApprovalTaskRead.model_validate(task)


@router.get("/notifications", response_model=list[NotificationRead])
async def list_notifications(
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationRead]:
    rows = list(
        (
            await db.execute(
                select(RetailNotification)
                .where(RetailNotification.organization_id == current_user.organization_id)
                .order_by(desc(RetailNotification.created_at))
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [NotificationRead.model_validate(r) for r in rows]


@router.post("/notifications/{notification_id}/read", response_model=NotificationRead)
async def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> NotificationRead:
    notif = (
        await db.execute(
            select(RetailNotification).where(
                RetailNotification.id == notification_id,
                RetailNotification.organization_id == current_user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if not notif:
        raise NotFoundError("Notification not found.")
    notif.is_read = True
    await db.flush()
    return NotificationRead.model_validate(notif)
