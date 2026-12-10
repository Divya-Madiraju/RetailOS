"""Multi-store, regional hierarchy, and branch comparison endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.identity import User
from app.models.store import BranchStaffAssignment, Region, StoreBranch
from app.schemas.store import (
    BranchComparisonRow,
    BranchMetricSnapshotCreate,
    BranchStaffAssignmentRead,
    BranchStaffAssignRequest,
    RegionCreate,
    RegionRead,
    StoreBranchCreate,
    StoreBranchRead,
    StoreBranchUpdate,
)
from app.services.store_service import (
    assign_staff_to_branch,
    compare_branches,
    create_branch,
    create_region,
    get_branch_or_404,
    update_branch,
    upsert_branch_metric_snapshot,
)

router = APIRouter(prefix="/stores", tags=["multi-store"])


@router.get("/regions", response_model=list[RegionRead])
async def list_regions(
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> list[RegionRead]:
    stmt = (
        select(Region)
        .where(Region.organization_id == current_user.organization_id)
        .order_by(Region.code)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    return [RegionRead.model_validate(r) for r in rows]


@router.post("/regions", response_model=RegionRead, status_code=status.HTTP_201_CREATED)
async def create_region_endpoint(
    payload: RegionCreate,
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> RegionRead:
    region = await create_region(db, current_user.organization_id, current_user.id, payload)
    return RegionRead.model_validate(region)


@router.get("/branches", response_model=PaginatedResponse[StoreBranchRead])
async def list_branches(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    region_id: str | None = None,
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[StoreBranchRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = select(StoreBranch).where(StoreBranch.organization_id == current_user.organization_id)
    if region_id:
        stmt = stmt.where(StoreBranch.region_id == region_id)
    stmt = stmt.order_by(StoreBranch.code)
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[StoreBranchRead](
        items=[StoreBranchRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post("/branches", response_model=StoreBranchRead, status_code=status.HTTP_201_CREATED)
async def create_branch_endpoint(
    payload: StoreBranchCreate,
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> StoreBranchRead:
    branch = await create_branch(db, current_user.organization_id, current_user.id, payload)
    return StoreBranchRead.model_validate(branch)


@router.get("/branches/comparison", response_model=list[BranchComparisonRow])
async def branch_comparison(
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[BranchComparisonRow]:
    return await compare_branches(db, current_user.organization_id)


@router.get("/branches/{branch_id}", response_model=StoreBranchRead)
async def get_branch(
    branch_id: str,
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> StoreBranchRead:
    branch = await get_branch_or_404(db, current_user.organization_id, branch_id)
    return StoreBranchRead.model_validate(branch)


@router.patch("/branches/{branch_id}", response_model=StoreBranchRead)
async def patch_branch(
    branch_id: str,
    payload: StoreBranchUpdate,
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> StoreBranchRead:
    branch = await update_branch(db, current_user.organization_id, branch_id, payload)
    return StoreBranchRead.model_validate(branch)


@router.post(
    "/branches/{branch_id}/staff",
    response_model=BranchStaffAssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
async def assign_branch_staff(
    branch_id: str,
    payload: BranchStaffAssignRequest,
    current_user: User = Depends(require_permissions("workforce:write")),
    db: AsyncSession = Depends(get_db),
) -> BranchStaffAssignmentRead:
    assignment = await assign_staff_to_branch(db, current_user.organization_id, branch_id, payload)
    return BranchStaffAssignmentRead.model_validate(assignment)


@router.get("/branches/{branch_id}/staff", response_model=list[BranchStaffAssignmentRead])
async def list_branch_staff(
    branch_id: str,
    current_user: User = Depends(require_permissions("workforce:read")),
    db: AsyncSession = Depends(get_db),
) -> list[BranchStaffAssignmentRead]:
    await get_branch_or_404(db, current_user.organization_id, branch_id)
    rows = list(
        (
            await db.execute(
                select(BranchStaffAssignment).where(BranchStaffAssignment.branch_id == branch_id)
            )
        )
        .scalars()
        .all()
    )
    return [BranchStaffAssignmentRead.model_validate(r) for r in rows]


@router.post("/branches/{branch_id}/metrics", status_code=status.HTTP_201_CREATED)
async def record_branch_metrics(
    branch_id: str,
    payload: BranchMetricSnapshotCreate,
    current_user: User = Depends(require_permissions("finance:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    snap = await upsert_branch_metric_snapshot(db, current_user.organization_id, branch_id, payload)
    return {"id": snap.id, "branch_id": snap.branch_id, "metric_date": str(snap.metric_date)}
