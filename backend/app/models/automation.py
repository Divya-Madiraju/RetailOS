"""ORM models for Automation Rules, Execution Logs, Approvals, and Notifications."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class AutomationRule(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Configurable business rule evaluating operational events and triggering actions."""

    __tablename__ = "automation_rules"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    condition_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AutomationExecutionLog(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Execution trace and failure record for automation rule runs."""

    __tablename__ = "automation_execution_logs"

    rule_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("automation_rules.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class ApprovalTask(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Authorized approval gate for sensitive automated or manual business actions."""

    __tablename__ = "approval_tasks"

    rule_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("automation_rules.id", ondelete="SET NULL"), nullable=True
    )
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True, nullable=False)
    requested_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    decision_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class RetailNotification(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Notification center message surfaced to store managers and admins."""

    __tablename__ = "retail_notifications"

    recipient_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    severity: Mapped[str] = mapped_column(String(24), default="info", nullable=False)
    category: Mapped[str] = mapped_column(String(48), default="operations", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reference_type: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
