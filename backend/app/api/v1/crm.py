"""Customer Relationship Management (CRM), loyalty, feedback, and retention endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.crm import Customer, CustomerFeedback, LoyaltyPointLedger, LoyaltyProgram
from app.models.identity import User
from app.schemas.crm import (
    CustomerAnalyticsSummary,
    CustomerCreate,
    CustomerFeedbackCreate,
    CustomerFeedbackRead,
    CustomerRead,
    CustomerUpdate,
    LoyaltyPointLedgerRead,
    LoyaltyPointsAdjustRequest,
    LoyaltyProgramRead,
    LoyaltyProgramUpsert,
)
from app.services.crm_service import (
    add_customer_feedback,
    adjust_loyalty_points,
    compute_crm_summary,
    create_customer,
    get_customer_or_404,
    get_customer_purchase_history,
    sync_customer_purchase_from_pos,
    update_customer,
    upsert_loyalty_program,
)

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("/customers", response_model=PaginatedResponse[CustomerRead])
async def list_customers(
    search: str | None = None,
    segment_tag: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    current_user: User = Depends(require_permissions("customers:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[CustomerRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = select(Customer).where(Customer.organization_id == current_user.organization_id)
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(
            Customer.full_name.ilike(pat)
            | Customer.email.ilike(pat)
            | Customer.phone.ilike(pat)
            | Customer.customer_code.ilike(pat)
        )
    if segment_tag:
        stmt = stmt.where(Customer.segment_tag == segment_tag)
    stmt = stmt.order_by(desc(Customer.created_at))
    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[CustomerRead](
        items=[CustomerRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post("/customers", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
async def create_customer_endpoint(
    payload: CustomerCreate,
    current_user: User = Depends(require_permissions("customers:write")),
    db: AsyncSession = Depends(get_db),
) -> CustomerRead:
    cust = await create_customer(db, current_user.organization_id, payload)
    return CustomerRead.model_validate(cust)


@router.get("/customers/summary", response_model=CustomerAnalyticsSummary)
async def crm_summary_endpoint(
    current_user: User = Depends(require_permissions("customers:read")),
    db: AsyncSession = Depends(get_db),
) -> CustomerAnalyticsSummary:
    return await compute_crm_summary(db, current_user.organization_id)


@router.get("/customers/{customer_id}", response_model=CustomerRead)
async def get_customer_endpoint(
    customer_id: str,
    current_user: User = Depends(require_permissions("customers:read")),
    db: AsyncSession = Depends(get_db),
) -> CustomerRead:
    cust = await get_customer_or_404(db, current_user.organization_id, customer_id)
    return CustomerRead.model_validate(cust)


@router.patch("/customers/{customer_id}", response_model=CustomerRead)
async def update_customer_endpoint(
    customer_id: str,
    payload: CustomerUpdate,
    current_user: User = Depends(require_permissions("customers:write")),
    db: AsyncSession = Depends(get_db),
) -> CustomerRead:
    cust = await update_customer(db, current_user.organization_id, customer_id, payload)
    return CustomerRead.model_validate(cust)


@router.post("/customers/{customer_id}/sync-order/{order_id}", response_model=CustomerRead)
async def sync_order_endpoint(
    customer_id: str,
    order_id: str,
    current_user: User = Depends(require_permissions("customers:write")),
    db: AsyncSession = Depends(get_db),
) -> CustomerRead:
    cust = await sync_customer_purchase_from_pos(
        db, current_user.organization_id, customer_id, order_id
    )
    return CustomerRead.model_validate(cust)


@router.get("/customers/{customer_id}/purchases")
async def purchase_history_endpoint(
    customer_id: str,
    current_user: User = Depends(require_permissions("customers:read")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    orders = await get_customer_purchase_history(db, current_user.organization_id, customer_id)
    return [
        {
            "order_id": o.id,
            "order_number": o.order_number,
            "status": o.status,
            "grand_total": str(o.grand_total),
            "created_at": o.created_at.isoformat(),
        }
        for o in orders
    ]


@router.post(
    "/customers/{customer_id}/points",
    response_model=LoyaltyPointLedgerRead,
    status_code=status.HTTP_201_CREATED,
)
async def adjust_points_endpoint(
    customer_id: str,
    payload: LoyaltyPointsAdjustRequest,
    current_user: User = Depends(require_permissions("customers:write")),
    db: AsyncSession = Depends(get_db),
) -> LoyaltyPointLedgerRead:
    entry = await adjust_loyalty_points(db, current_user.organization_id, customer_id, payload)
    return LoyaltyPointLedgerRead.model_validate(entry)


@router.get("/customers/{customer_id}/points", response_model=list[LoyaltyPointLedgerRead])
async def list_point_ledger(
    customer_id: str,
    current_user: User = Depends(require_permissions("customers:read")),
    db: AsyncSession = Depends(get_db),
) -> list[LoyaltyPointLedgerRead]:
    rows = list(
        (
            await db.execute(
                select(LoyaltyPointLedger)
                .where(
                    LoyaltyPointLedger.organization_id == current_user.organization_id,
                    LoyaltyPointLedger.customer_id == customer_id,
                )
                .order_by(desc(LoyaltyPointLedger.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [LoyaltyPointLedgerRead.model_validate(r) for r in rows]


@router.post(
    "/customers/{customer_id}/feedback",
    response_model=CustomerFeedbackRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_feedback_endpoint(
    customer_id: str,
    payload: CustomerFeedbackCreate,
    current_user: User = Depends(require_permissions("customers:write")),
    db: AsyncSession = Depends(get_db),
) -> CustomerFeedbackRead:
    fb = await add_customer_feedback(db, current_user.organization_id, customer_id, payload)
    return CustomerFeedbackRead.model_validate(fb)


@router.get("/customers/{customer_id}/feedback", response_model=list[CustomerFeedbackRead])
async def list_feedback_endpoint(
    customer_id: str,
    current_user: User = Depends(require_permissions("customers:read")),
    db: AsyncSession = Depends(get_db),
) -> list[CustomerFeedbackRead]:
    rows = list(
        (
            await db.execute(
                select(CustomerFeedback)
                .where(
                    CustomerFeedback.organization_id == current_user.organization_id,
                    CustomerFeedback.customer_id == customer_id,
                )
                .order_by(desc(CustomerFeedback.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [CustomerFeedbackRead.model_validate(r) for r in rows]


@router.put("/loyalty-program", response_model=LoyaltyProgramRead)
async def upsert_loyalty_program_endpoint(
    payload: LoyaltyProgramUpsert,
    current_user: User = Depends(require_permissions("customers:write")),
    db: AsyncSession = Depends(get_db),
) -> LoyaltyProgramRead:
    prog = await upsert_loyalty_program(db, current_user.organization_id, payload)
    return LoyaltyProgramRead.model_validate(prog)


@router.get("/loyalty-program", response_model=LoyaltyProgramRead | None)
async def get_loyalty_program_endpoint(
    current_user: User = Depends(require_permissions("customers:read")),
    db: AsyncSession = Depends(get_db),
) -> LoyaltyProgramRead | None:
    prog = (
        await db.execute(
            select(LoyaltyProgram).where(
                LoyaltyProgram.organization_id == current_user.organization_id
            )
        )
    ).scalar_one_or_none()
    return LoyaltyProgramRead.model_validate(prog) if prog else None
