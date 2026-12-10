"""Automation engine execution, alert evaluation, and approval workflow service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.models.automation import (
    ApprovalTask,
    AutomationExecutionLog,
    AutomationRule,
    RetailNotification,
)
from app.services.auth_service import record_audit_log
from app.services.inventory_service import get_inventory_alerts


async def evaluate_automation_rules(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
) -> dict:
    """Evaluate all active automation rules against live operational state."""
    rules = list(
        (
            await db.execute(
                select(AutomationRule).where(
                    AutomationRule.organization_id == org_id,
                    AutomationRule.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    alerts = await get_inventory_alerts(db, org_id, expiry_horizon_days=30)
    low_stock_alerts = [a for a in alerts if a.alert_type == "low_stock"]
    expiry_alerts = [a for a in alerts if a.alert_type == "expiring_soon"]

    executions = 0
    notifications_created = 0
    approvals_created = 0

    for rule in rules:
        matched_items = []
        if rule.trigger_type == "low_stock":
            matched_items = low_stock_alerts
        elif rule.trigger_type == "expiring_batch":
            matched_items = expiry_alerts

        if not matched_items:
            db.add(
                AutomationExecutionLog(
                    organization_id=org_id,
                    rule_id=rule.id,
                    status="skipped",
                    summary=f"No matching events for trigger '{rule.trigger_type}'",
                )
            )
            executions += 1
            continue

        for item in matched_items[:10]:
            if rule.requires_approval:
                db.add(
                    ApprovalTask(
                        organization_id=org_id,
                        rule_id=rule.id,
                        action_type=rule.action_type,
                        title=f"[{rule.name}] {item.sku}: {item.detail}",
                        requested_by_user_id=actor_id,
                        context={
                            "sku": item.sku,
                            "warehouse_id": item.warehouse_id,
                            "variant_id": item.variant_id,
                            "quantity_on_hand": item.quantity_on_hand,
                        },
                    )
                )
                approvals_created += 1
            else:
                db.add(
                    RetailNotification(
                        organization_id=org_id,
                        severity="warning",
                        category="inventory",
                        title=f"{rule.name}: {item.sku}",
                        message=item.detail,
                        reference_type="product_variant",
                        reference_id=item.variant_id,
                    )
                )
                notifications_created += 1

        db.add(
            AutomationExecutionLog(
                organization_id=org_id,
                rule_id=rule.id,
                status="pending_approval" if rule.requires_approval else "executed",
                summary=f"Processed {len(matched_items)} matched items",
                payload={"matched_count": len(matched_items)},
            )
        )
        executions += 1

    await db.flush()
    return {
        "rules_evaluated": executions,
        "notifications_created": notifications_created,
        "approvals_created": approvals_created,
    }


async def decide_approval_task(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    task_id: str,
    approve: bool,
    notes: str = "",
) -> ApprovalTask:
    task = (
        await db.execute(
            select(ApprovalTask).where(
                ApprovalTask.id == task_id,
                ApprovalTask.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not task:
        raise NotFoundError("Approval task not found.")
    if task.status != "pending":
        raise ValidationError("Approval task is already resolved.")

    task.status = "approved" if approve else "rejected"
    task.decided_by_user_id = actor_id
    task.decision_notes = notes
    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action=f"automation.approval_{task.status}",
        resource_type="approval_task",
        resource_id=task.id,
        details={"title": task.title},
    )
    await db.flush()
    return task
