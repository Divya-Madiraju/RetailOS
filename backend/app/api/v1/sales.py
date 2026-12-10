"""Sales orders, salesperson performance, return requests, and refund analytics API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.identity import User
from app.models.sales import ReturnRequest, SalesOrder
from app.schemas.sales import (
    ReturnAnalyticsSummary,
    ReturnRequestCreate,
    ReturnRequestRead,
    SalesOrderCreate,
    SalesOrderRead,
    SalesOrderStatusUpdate,
    SalespersonPerformanceRow,
)
from app.services.sales_service import (
    approve_and_complete_return,
    compute_return_analytics,
    create_return_request,
    create_sales_order,
    get_sales_order_or_404,
    salesperson_performance,
    update_sales_order_status,
)

router = APIRouter(prefix="/sales", tags=["sales-and-returns"])


@router.get("/orders", response_model=PaginatedResponse[SalesOrderRead])
async def list_sales_orders(
    branch_id: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("sales:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[SalesOrderRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = (
        select(SalesOrder)
        .where(SalesOrder.organization_id == current_user.organization_id)
        .options(selectinload(SalesOrder.items))
    )
    if branch_id:
        stmt = stmt.where(SalesOrder.branch_id == branch_id)
    if status_filter:
        stmt = stmt.where(SalesOrder.status == status_filter)
    stmt = stmt.order_by(desc(SalesOrder.ordered_at))
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[SalesOrderRead](
        items=[SalesOrderRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post("/orders", response_model=SalesOrderRead, status_code=status.HTTP_201_CREATED)
async def create_sales_order_endpoint(
    payload: SalesOrderCreate,
    current_user: User = Depends(require_permissions("sales:write")),
    db: AsyncSession = Depends(get_db),
) -> SalesOrderRead:
    order = await create_sales_order(db, current_user.organization_id, current_user.id, payload)
    return SalesOrderRead.model_validate(order)


@router.get("/orders/{order_id}", response_model=SalesOrderRead)
async def get_sales_order_endpoint(
    order_id: str,
    current_user: User = Depends(require_permissions("sales:read")),
    db: AsyncSession = Depends(get_db),
) -> SalesOrderRead:
    order = await get_sales_order_or_404(db, current_user.organization_id, order_id)
    return SalesOrderRead.model_validate(order)


@router.patch("/orders/{order_id}/status", response_model=SalesOrderRead)
async def patch_sales_order_status(
    order_id: str,
    payload: SalesOrderStatusUpdate,
    current_user: User = Depends(require_permissions("sales:write")),
    db: AsyncSession = Depends(get_db),
) -> SalesOrderRead:
    order = await update_sales_order_status(
        db, current_user.organization_id, current_user.id, order_id, payload
    )
    return SalesOrderRead.model_validate(order)


@router.get("/salesperson-performance", response_model=list[SalespersonPerformanceRow])
async def salesperson_performance_endpoint(
    current_user: User = Depends(require_permissions("sales:read")),
    db: AsyncSession = Depends(get_db),
) -> list[SalespersonPerformanceRow]:
    return await salesperson_performance(db, current_user.organization_id)


@router.get("/returns", response_model=PaginatedResponse[ReturnRequestRead])
async def list_returns(
    is_suspicious: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("sales:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ReturnRequestRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = (
        select(ReturnRequest)
        .where(ReturnRequest.organization_id == current_user.organization_id)
        .options(selectinload(ReturnRequest.items))
    )
    if is_suspicious is not None:
        stmt = stmt.where(ReturnRequest.is_suspicious == is_suspicious)
    stmt = stmt.order_by(desc(ReturnRequest.created_at))
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[ReturnRequestRead](
        items=[ReturnRequestRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post("/returns", response_model=ReturnRequestRead, status_code=status.HTTP_201_CREATED)
async def create_return_endpoint(
    payload: ReturnRequestCreate,
    current_user: User = Depends(require_permissions("sales:write")),
    db: AsyncSession = Depends(get_db),
) -> ReturnRequestRead:
    ret = await create_return_request(db, current_user.organization_id, payload)
    return ReturnRequestRead.model_validate(ret)


@router.post("/returns/{return_id}/decision", response_model=ReturnRequestRead)
async def decide_return_endpoint(
    return_id: str,
    approve: bool = Query(default=True),
    current_user: User = Depends(require_permissions("returns:approve")),
    db: AsyncSession = Depends(get_db),
) -> ReturnRequestRead:
    ret = await approve_and_complete_return(
        db, current_user.organization_id, current_user.id, return_id, approve=approve
    )
    return ReturnRequestRead.model_validate(ret)


@router.get("/returns/analytics", response_model=ReturnAnalyticsSummary)
async def return_analytics_endpoint(
    current_user: User = Depends(require_permissions("sales:read")),
    db: AsyncSession = Depends(get_db),
) -> ReturnAnalyticsSummary:
    return await compute_return_analytics(db, current_user.organization_id)
