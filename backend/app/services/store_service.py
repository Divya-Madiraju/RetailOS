"""Multi-store, regional management, staff assignment, and branch comparison service."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.identity import User
from app.models.store import (
    BranchMetricSnapshot,
    BranchStaffAssignment,
    Region,
    StoreBranch,
)
from app.schemas.store import (
    BranchComparisonRow,
    BranchMetricSnapshotCreate,
    BranchStaffAssignRequest,
    RegionCreate,
    StoreBranchCreate,
    StoreBranchUpdate,
)
from app.services.auth_service import record_audit_log


async def create_region(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: RegionCreate,
) -> Region:
    """Create a retail region scoped to the organization."""
    existing = (
        await db.execute(
            select(Region).where(
                Region.organization_id == org_id,
                Region.code == payload.code.upper(),
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Region code '{payload.code.upper()}' already exists.")

    region = Region(
        organization_id=org_id,
        code=payload.code.upper(),
        name=payload.name,
        country=payload.country,
        manager_user_id=payload.manager_user_id,
        monthly_target_revenue=payload.monthly_target_revenue,
    )
    db.add(region)
    await db.flush()
    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="region.created",
        resource_type="region",
        resource_id=region.id,
        details={"code": region.code},
    )
    return region


async def create_branch(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: StoreBranchCreate,
) -> StoreBranch:
    """Register a new retail store branch."""
    existing = (
        await db.execute(
            select(StoreBranch).where(
                StoreBranch.organization_id == org_id,
                StoreBranch.code == payload.code.upper(),
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Branch code '{payload.code.upper()}' already exists.")

    if payload.region_id:
        region = (
            await db.execute(
                select(Region).where(
                    Region.id == payload.region_id,
                    Region.organization_id == org_id,
                )
            )
        ).scalar_one_or_none()
        if not region:
            raise NotFoundError("Region not found.")

    branch = StoreBranch(
        organization_id=org_id,
        region_id=payload.region_id,
        code=payload.code.upper(),
        name=payload.name,
        store_type=payload.store_type,
        address_line1=payload.address_line1,
        city=payload.city,
        state=payload.state,
        country=payload.country,
        postal_code=payload.postal_code,
        phone=payload.phone,
        email=payload.email,
        tax_rate_pct=payload.tax_rate_pct,
        operating_hours=payload.operating_hours,
        floor_area_sqft=payload.floor_area_sqft,
    )
    db.add(branch)
    await db.flush()
    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="branch.created",
        resource_type="store_branch",
        resource_id=branch.id,
        details={"code": branch.code, "store_type": branch.store_type},
    )
    return branch


async def get_branch_or_404(db: AsyncSession, org_id: str, branch_id: str) -> StoreBranch:
    branch = (
        await db.execute(
            select(StoreBranch).where(
                StoreBranch.id == branch_id,
                StoreBranch.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if not branch:
        raise NotFoundError("Store branch not found.")
    return branch


async def update_branch(
    db: AsyncSession,
    org_id: str,
    branch_id: str,
    payload: StoreBranchUpdate,
) -> StoreBranch:
    branch = await get_branch_or_404(db, org_id, branch_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(branch, field, value)
    await db.flush()
    return branch


async def assign_staff_to_branch(
    db: AsyncSession,
    org_id: str,
    branch_id: str,
    payload: BranchStaffAssignRequest,
) -> BranchStaffAssignment:
    await get_branch_or_404(db, org_id, branch_id)
    user = (
        await db.execute(
            select(User).where(User.id == payload.user_id, User.organization_id == org_id)
        )
    ).scalar_one_or_none()
    if not user:
        raise NotFoundError("Staff user not found in organization.")

    existing = (
        await db.execute(
            select(BranchStaffAssignment).where(
                BranchStaffAssignment.branch_id == branch_id,
                BranchStaffAssignment.user_id == payload.user_id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.assignment_role = payload.assignment_role
        existing.is_primary = payload.is_primary
        existing.is_active = True
        await db.flush()
        return existing

    assignment = BranchStaffAssignment(
        organization_id=org_id,
        branch_id=branch_id,
        user_id=payload.user_id,
        assignment_role=payload.assignment_role,
        is_primary=payload.is_primary,
    )
    db.add(assignment)
    if payload.is_primary:
        user.default_branch_id = branch_id
    await db.flush()
    return assignment


async def upsert_branch_metric_snapshot(
    db: AsyncSession,
    org_id: str,
    branch_id: str,
    payload: BranchMetricSnapshotCreate,
) -> BranchMetricSnapshot:
    await get_branch_or_404(db, org_id, branch_id)
    existing = (
        await db.execute(
            select(BranchMetricSnapshot).where(
                BranchMetricSnapshot.branch_id == branch_id,
                BranchMetricSnapshot.metric_date == payload.metric_date,
            )
        )
    ).scalar_one_or_none()
    if existing:
        for field, value in payload.model_dump().items():
            setattr(existing, field, value)
        await db.flush()
        return existing

    snap = BranchMetricSnapshot(
        organization_id=org_id,
        branch_id=branch_id,
        **payload.model_dump(),
    )
    db.add(snap)
    await db.flush()
    return snap


async def compare_branches(db: AsyncSession, org_id: str) -> list[BranchComparisonRow]:
    """Compute cross-branch revenue, basket size, conversion, and revenue/sqft."""
    branches = list(
        (
            await db.execute(
                select(StoreBranch)
                .where(StoreBranch.organization_id == org_id)
                .order_by(StoreBranch.code)
            )
        )
        .scalars()
        .all()
    )
    agg_stmt = (
        select(
            BranchMetricSnapshot.branch_id,
            func.coalesce(func.sum(BranchMetricSnapshot.gross_revenue), 0),
            func.coalesce(func.sum(BranchMetricSnapshot.net_revenue), 0),
            func.coalesce(func.sum(BranchMetricSnapshot.transaction_count), 0),
            func.coalesce(func.sum(BranchMetricSnapshot.footfall_count), 0),
        )
        .where(BranchMetricSnapshot.organization_id == org_id)
        .group_by(BranchMetricSnapshot.branch_id)
    )
    metrics_by_branch = {
        row[0]: (
            Decimal(str(row[1])),
            Decimal(str(row[2])),
            int(row[3]),
            int(row[4]),
        )
        for row in (await db.execute(agg_stmt)).all()
    }

    rows: list[BranchComparisonRow] = []
    for br in branches:
        gross, net, tx_count, footfall = metrics_by_branch.get(
            br.id, (Decimal("0.00"), Decimal("0.00"), 0, 0)
        )
        avg_basket = (net / tx_count).quantize(Decimal("0.01")) if tx_count > 0 else Decimal("0.00")
        conv = (
            (Decimal(tx_count) / Decimal(footfall) * Decimal("100")).quantize(Decimal("0.01"))
            if footfall > 0
            else Decimal("0.00")
        )
        rev_sqft = (
            (net / Decimal(br.floor_area_sqft)).quantize(Decimal("0.01"))
            if br.floor_area_sqft > 0
            else Decimal("0.00")
        )
        rows.append(
            BranchComparisonRow(
                branch_id=br.id,
                branch_code=br.code,
                branch_name=br.name,
                region_id=br.region_id,
                store_type=br.store_type,
                total_gross_revenue=gross,
                total_net_revenue=net,
                total_transactions=tx_count,
                avg_basket_value=avg_basket,
                conversion_rate_pct=conv,
                revenue_per_sqft=rev_sqft,
            )
        )
    return sorted(rows, key=lambda r: r.total_net_revenue, reverse=True)
