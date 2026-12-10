"""Inventory, warehouse, transfer, batch expiry, reconciliation, and valuation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.identity import User
from app.models.inventory import (
    InventoryBalance,
    StockBatch,
    StockMovement,
    StockTransfer,
    Warehouse,
)
from app.schemas.inventory import (
    InventoryAlertItem,
    InventoryBalanceRead,
    InventoryReconciliationCreate,
    InventoryReconciliationRead,
    InventoryValuationSummary,
    StockAdjustRequest,
    StockBatchRead,
    StockMovementRead,
    StockTransferCreate,
    StockTransferRead,
    WarehouseCreate,
    WarehouseRead,
)
from app.services.inventory_service import (
    adjust_stock,
    compute_inventory_valuation,
    create_stock_transfer,
    create_warehouse,
    dispatch_stock_transfer,
    get_inventory_alerts,
    receive_stock_transfer,
    reconcile_inventory,
)

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("/warehouses", response_model=list[WarehouseRead])
async def list_warehouses(
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> list[WarehouseRead]:
    rows = list(
        (
            await db.execute(
                select(Warehouse)
                .where(Warehouse.organization_id == current_user.organization_id)
                .order_by(Warehouse.code)
            )
        )
        .scalars()
        .all()
    )
    return [WarehouseRead.model_validate(r) for r in rows]


@router.post("/warehouses", response_model=WarehouseRead, status_code=status.HTTP_201_CREATED)
async def create_warehouse_endpoint(
    payload: WarehouseCreate,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> WarehouseRead:
    wh = await create_warehouse(db, current_user.organization_id, payload)
    return WarehouseRead.model_validate(wh)


@router.get("/balances", response_model=PaginatedResponse[InventoryBalanceRead])
async def list_balances(
    warehouse_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[InventoryBalanceRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = select(InventoryBalance).where(
        InventoryBalance.organization_id == current_user.organization_id
    )
    if warehouse_id:
        stmt = stmt.where(InventoryBalance.warehouse_id == warehouse_id)
    stmt = stmt.order_by(InventoryBalance.updated_at.desc())
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[InventoryBalanceRead](
        items=[InventoryBalanceRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post("/adjust", response_model=InventoryBalanceRead)
async def adjust_stock_endpoint(
    payload: StockAdjustRequest,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> InventoryBalanceRead:
    bal = await adjust_stock(db, current_user.organization_id, current_user.id, payload)
    return InventoryBalanceRead.model_validate(bal)


@router.get("/movements", response_model=PaginatedResponse[StockMovementRead])
async def list_movements(
    warehouse_id: str | None = None,
    variant_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[StockMovementRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = select(StockMovement).where(
        StockMovement.organization_id == current_user.organization_id
    )
    if warehouse_id:
        stmt = stmt.where(StockMovement.warehouse_id == warehouse_id)
    if variant_id:
        stmt = stmt.where(StockMovement.variant_id == variant_id)
    stmt = stmt.order_by(desc(StockMovement.created_at))
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[StockMovementRead](
        items=[StockMovementRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.get("/batches", response_model=list[StockBatchRead])
async def list_batches(
    warehouse_id: str | None = None,
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> list[StockBatchRead]:
    stmt = select(StockBatch).where(
        StockBatch.organization_id == current_user.organization_id,
        StockBatch.quantity_remaining > 0,
    )
    if warehouse_id:
        stmt = stmt.where(StockBatch.warehouse_id == warehouse_id)
    stmt = stmt.order_by(StockBatch.expiry_date.asc().nulls_last())
    rows = list((await db.execute(stmt)).scalars().all())
    return [StockBatchRead.model_validate(r) for r in rows]


@router.post("/transfers", response_model=StockTransferRead, status_code=status.HTTP_201_CREATED)
async def create_transfer_endpoint(
    payload: StockTransferCreate,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> StockTransferRead:
    trf = await create_stock_transfer(db, current_user.organization_id, current_user.id, payload)
    return StockTransferRead.model_validate(trf)


@router.post("/transfers/{transfer_id}/dispatch", response_model=StockTransferRead)
async def dispatch_transfer_endpoint(
    transfer_id: str,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> StockTransferRead:
    trf = await dispatch_stock_transfer(
        db, current_user.organization_id, current_user.id, transfer_id
    )
    return StockTransferRead.model_validate(trf)


@router.post("/transfers/{transfer_id}/receive", response_model=StockTransferRead)
async def receive_transfer_endpoint(
    transfer_id: str,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> StockTransferRead:
    trf = await receive_stock_transfer(
        db, current_user.organization_id, current_user.id, transfer_id
    )
    return StockTransferRead.model_validate(trf)


@router.get("/transfers", response_model=list[StockTransferRead])
async def list_transfers(
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> list[StockTransferRead]:
    from sqlalchemy.orm import selectinload

    rows = list(
        (
            await db.execute(
                select(StockTransfer)
                .where(StockTransfer.organization_id == current_user.organization_id)
                .options(selectinload(StockTransfer.items))
                .order_by(StockTransfer.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [StockTransferRead.model_validate(r) for r in rows]


@router.post(
    "/reconciliations",
    response_model=InventoryReconciliationRead,
    status_code=status.HTTP_201_CREATED,
)
async def reconcile_endpoint(
    payload: InventoryReconciliationCreate,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> InventoryReconciliationRead:
    rec = await reconcile_inventory(db, current_user.organization_id, current_user.id, payload)
    return InventoryReconciliationRead.model_validate(rec)


@router.get("/alerts", response_model=list[InventoryAlertItem])
async def inventory_alerts_endpoint(
    expiry_horizon_days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> list[InventoryAlertItem]:
    return await get_inventory_alerts(db, current_user.organization_id, expiry_horizon_days)


@router.get("/valuation", response_model=InventoryValuationSummary)
async def inventory_valuation_endpoint(
    warehouse_id: str | None = None,
    current_user: User = Depends(require_permissions("inventory:read")),
    db: AsyncSession = Depends(get_db),
) -> InventoryValuationSummary:
    return await compute_inventory_valuation(db, current_user.organization_id, warehouse_id)
