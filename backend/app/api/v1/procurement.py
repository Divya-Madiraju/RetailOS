"""Suppliers, quotations, purchase orders, goods receiving, payments, and scorecards API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.identity import User
from app.models.procurement import (
    PurchaseOrder,
    Supplier,
    SupplierPayment,
    SupplierQuotation,
)
from app.schemas.procurement import (
    GoodsReceiptCreate,
    GoodsReceiptRead,
    PurchaseOrderCreate,
    PurchaseOrderRead,
    SupplierCreate,
    SupplierPaymentCreate,
    SupplierPaymentRead,
    SupplierQuotationCreate,
    SupplierQuotationRead,
    SupplierRead,
    SupplierScorecard,
)
from app.services.procurement_service import (
    approve_purchase_order,
    compute_supplier_scorecards,
    create_purchase_order,
    create_quotation,
    create_supplier,
    get_po_or_404,
    receive_goods,
    record_supplier_payment,
)

router = APIRouter(prefix="/procurement", tags=["procurement"])


@router.get("/suppliers", response_model=list[SupplierRead])
async def list_suppliers(
    current_user: User = Depends(require_permissions("suppliers:read")),
    db: AsyncSession = Depends(get_db),
) -> list[SupplierRead]:
    rows = list(
        (
            await db.execute(
                select(Supplier)
                .where(Supplier.organization_id == current_user.organization_id)
                .order_by(Supplier.name)
            )
        )
        .scalars()
        .all()
    )
    return [SupplierRead.model_validate(r) for r in rows]


@router.post("/suppliers", response_model=SupplierRead, status_code=status.HTTP_201_CREATED)
async def create_supplier_endpoint(
    payload: SupplierCreate,
    current_user: User = Depends(require_permissions("suppliers:write")),
    db: AsyncSession = Depends(get_db),
) -> SupplierRead:
    sup = await create_supplier(db, current_user.organization_id, payload)
    return SupplierRead.model_validate(sup)


@router.get("/suppliers/scorecards", response_model=list[SupplierScorecard])
async def supplier_scorecards_endpoint(
    current_user: User = Depends(require_permissions("suppliers:read")),
    db: AsyncSession = Depends(get_db),
) -> list[SupplierScorecard]:
    return await compute_supplier_scorecards(db, current_user.organization_id)


@router.post(
    "/quotations", response_model=SupplierQuotationRead, status_code=status.HTTP_201_CREATED
)
async def create_quotation_endpoint(
    payload: SupplierQuotationCreate,
    current_user: User = Depends(require_permissions("suppliers:write")),
    db: AsyncSession = Depends(get_db),
) -> SupplierQuotationRead:
    quote = await create_quotation(db, current_user.organization_id, payload)
    return SupplierQuotationRead.model_validate(quote)


@router.get("/quotations", response_model=list[SupplierQuotationRead])
async def list_quotations(
    variant_id: str | None = None,
    current_user: User = Depends(require_permissions("suppliers:read")),
    db: AsyncSession = Depends(get_db),
) -> list[SupplierQuotationRead]:
    stmt = select(SupplierQuotation).where(
        SupplierQuotation.organization_id == current_user.organization_id
    )
    if variant_id:
        stmt = stmt.where(SupplierQuotation.variant_id == variant_id)
    stmt = stmt.order_by(SupplierQuotation.quoted_unit_cost.asc())
    rows = list((await db.execute(stmt)).scalars().all())
    return [SupplierQuotationRead.model_validate(r) for r in rows]


@router.get("/purchase-orders", response_model=PaginatedResponse[PurchaseOrderRead])
async def list_purchase_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("suppliers:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PurchaseOrderRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = (
        select(PurchaseOrder)
        .where(PurchaseOrder.organization_id == current_user.organization_id)
        .options(selectinload(PurchaseOrder.items))
        .order_by(desc(PurchaseOrder.created_at))
    )
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[PurchaseOrderRead](
        items=[PurchaseOrderRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post(
    "/purchase-orders", response_model=PurchaseOrderRead, status_code=status.HTTP_201_CREATED
)
async def create_po_endpoint(
    payload: PurchaseOrderCreate,
    current_user: User = Depends(require_permissions("suppliers:write")),
    db: AsyncSession = Depends(get_db),
) -> PurchaseOrderRead:
    po = await create_purchase_order(db, current_user.organization_id, current_user.id, payload)
    return PurchaseOrderRead.model_validate(po)


@router.get("/purchase-orders/{po_id}", response_model=PurchaseOrderRead)
async def get_po_endpoint(
    po_id: str,
    current_user: User = Depends(require_permissions("suppliers:read")),
    db: AsyncSession = Depends(get_db),
) -> PurchaseOrderRead:
    po = await get_po_or_404(db, current_user.organization_id, po_id)
    return PurchaseOrderRead.model_validate(po)


@router.post("/purchase-orders/{po_id}/approve", response_model=PurchaseOrderRead)
async def approve_po_endpoint(
    po_id: str,
    current_user: User = Depends(require_permissions("suppliers:write")),
    db: AsyncSession = Depends(get_db),
) -> PurchaseOrderRead:
    po = await approve_purchase_order(db, current_user.organization_id, current_user.id, po_id)
    return PurchaseOrderRead.model_validate(po)


@router.post(
    "/purchase-orders/{po_id}/receive",
    response_model=GoodsReceiptRead,
    status_code=status.HTTP_201_CREATED,
)
async def receive_po_endpoint(
    po_id: str,
    payload: GoodsReceiptCreate,
    current_user: User = Depends(require_permissions("suppliers:write")),
    db: AsyncSession = Depends(get_db),
) -> GoodsReceiptRead:
    grn = await receive_goods(db, current_user.organization_id, current_user.id, po_id, payload)
    return GoodsReceiptRead.model_validate(grn)


@router.post("/payments", response_model=SupplierPaymentRead, status_code=status.HTTP_201_CREATED)
async def create_payment_endpoint(
    payload: SupplierPaymentCreate,
    current_user: User = Depends(require_permissions("finance:write")),
    db: AsyncSession = Depends(get_db),
) -> SupplierPaymentRead:
    pmt = await record_supplier_payment(db, current_user.organization_id, payload)
    return SupplierPaymentRead.model_validate(pmt)


@router.get("/payments", response_model=list[SupplierPaymentRead])
async def list_payments_endpoint(
    current_user: User = Depends(require_permissions("finance:read")),
    db: AsyncSession = Depends(get_db),
) -> list[SupplierPaymentRead]:
    rows = list(
        (
            await db.execute(
                select(SupplierPayment)
                .where(SupplierPayment.organization_id == current_user.organization_id)
                .order_by(desc(SupplierPayment.paid_at))
            )
        )
        .scalars()
        .all()
    )
    return [SupplierPaymentRead.model_validate(r) for r in rows]
