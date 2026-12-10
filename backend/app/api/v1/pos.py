"""Point-of-Sale (POS) registers, shifts, checkout, receipts, and refunds endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.identity import User
from app.models.pos import CashRegister, POSOrder, RegisterSession
from app.schemas.pos import (
    CashRegisterCreate,
    CashRegisterRead,
    CloseRegisterSessionRequest,
    OpenRegisterSessionRequest,
    POSCheckoutRequest,
    POSOrderRead,
    POSPaymentInput,
    POSRefundRequest,
    RegisterSessionRead,
)
from app.services.pos_service import (
    cancel_pos_order,
    close_register_session,
    complete_held_order,
    create_pos_order,
    create_register,
    get_pos_order_or_404,
    open_register_session,
    refund_pos_order,
)

router = APIRouter(prefix="/pos", tags=["pos"])


@router.get("/registers", response_model=list[CashRegisterRead])
async def list_registers(
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> list[CashRegisterRead]:
    rows = list(
        (
            await db.execute(
                select(CashRegister)
                .where(CashRegister.organization_id == current_user.organization_id)
                .order_by(CashRegister.code)
            )
        )
        .scalars()
        .all()
    )
    return [CashRegisterRead.model_validate(r) for r in rows]


@router.post("/registers", response_model=CashRegisterRead, status_code=status.HTTP_201_CREATED)
async def create_register_endpoint(
    payload: CashRegisterCreate,
    current_user: User = Depends(require_permissions("pos:close_register")),
    db: AsyncSession = Depends(get_db),
) -> CashRegisterRead:
    reg = await create_register(db, current_user.organization_id, payload)
    return CashRegisterRead.model_validate(reg)


@router.get("/sessions", response_model=list[RegisterSessionRead])
async def list_sessions(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> list[RegisterSessionRead]:
    stmt = select(RegisterSession).where(
        RegisterSession.organization_id == current_user.organization_id
    )
    if status_filter:
        stmt = stmt.where(RegisterSession.status == status_filter)
    stmt = stmt.order_by(desc(RegisterSession.opened_at))
    rows = list((await db.execute(stmt)).scalars().all())
    return [RegisterSessionRead.model_validate(r) for r in rows]


@router.post(
    "/sessions/open",
    response_model=RegisterSessionRead,
    status_code=status.HTTP_201_CREATED,
)
async def open_session_endpoint(
    payload: OpenRegisterSessionRequest,
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> RegisterSessionRead:
    sess = await open_register_session(
        db, current_user.organization_id, current_user.id, payload
    )
    return RegisterSessionRead.model_validate(sess)


@router.post("/sessions/{session_id}/close", response_model=RegisterSessionRead)
async def close_session_endpoint(
    session_id: str,
    payload: CloseRegisterSessionRequest,
    current_user: User = Depends(require_permissions("pos:close_register")),
    db: AsyncSession = Depends(get_db),
) -> RegisterSessionRead:
    sess = await close_register_session(
        db, current_user.organization_id, current_user.id, session_id, payload
    )
    return RegisterSessionRead.model_validate(sess)


@router.post("/orders", response_model=POSOrderRead, status_code=status.HTTP_201_CREATED)
async def checkout_endpoint(
    payload: POSCheckoutRequest,
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> POSOrderRead:
    order = await create_pos_order(db, current_user.organization_id, current_user.id, payload)
    return POSOrderRead.model_validate(order)


@router.get("/orders", response_model=PaginatedResponse[POSOrderRead])
async def list_pos_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[POSOrderRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = (
        select(POSOrder)
        .where(POSOrder.organization_id == current_user.organization_id)
        .options(selectinload(POSOrder.items), selectinload(POSOrder.payments))
    )
    if status_filter:
        stmt = stmt.where(POSOrder.status == status_filter)
    stmt = stmt.order_by(desc(POSOrder.created_at))
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[POSOrderRead](
        items=[POSOrderRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.get("/orders/{order_id}", response_model=POSOrderRead)
async def get_pos_order_endpoint(
    order_id: str,
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> POSOrderRead:
    order = await get_pos_order_or_404(db, current_user.organization_id, order_id)
    return POSOrderRead.model_validate(order)


@router.post("/orders/{order_id}/complete", response_model=POSOrderRead)
async def complete_held_order_endpoint(
    order_id: str,
    payments: list[POSPaymentInput],
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> POSOrderRead:
    order = await complete_held_order(
        db, current_user.organization_id, current_user.id, order_id, payments
    )
    return POSOrderRead.model_validate(order)


@router.post("/orders/{order_id}/cancel", response_model=POSOrderRead)
async def cancel_pos_order_endpoint(
    order_id: str,
    current_user: User = Depends(require_permissions("pos:refund")),
    db: AsyncSession = Depends(get_db),
) -> POSOrderRead:
    order = await cancel_pos_order(db, current_user.organization_id, current_user.id, order_id)
    return POSOrderRead.model_validate(order)


@router.post("/orders/{order_id}/refund", response_model=POSOrderRead)
async def refund_pos_order_endpoint(
    order_id: str,
    payload: POSRefundRequest,
    current_user: User = Depends(require_permissions("pos:refund")),
    db: AsyncSession = Depends(get_db),
) -> POSOrderRead:
    order = await refund_pos_order(
        db, current_user.organization_id, current_user.id, order_id, payload
    )
    return POSOrderRead.model_validate(order)


@router.get("/orders/{order_id}/receipt")
async def get_printable_receipt(
    order_id: str,
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    order = await get_pos_order_or_404(db, current_user.organization_id, order_id)
    return {
        "receipt_number": order.receipt_number,
        "order_number": order.order_number,
        "status": order.status,
        "issued_at": order.created_at.isoformat(),
        "signature": order.receipt_signature,
        "lines": [
            {
                "sku": it.sku,
                "name": it.product_name,
                "qty": it.quantity,
                "unit_price": str(it.unit_price),
                "discount": str(it.discount_amount),
                "tax": str(it.tax_amount),
                "total": str(it.line_total),
            }
            for it in order.items
        ],
        "totals": {
            "subtotal": str(order.subtotal),
            "discount_total": str(order.discount_total),
            "tax_total": str(order.tax_total),
            "grand_total": str(order.grand_total),
            "amount_paid": str(order.amount_paid),
            "change_due": str(order.change_due),
        },
        "payments": [
            {"method": p.method, "amount": str(p.amount), "status": p.status}
            for p in order.payments
        ],
    }
