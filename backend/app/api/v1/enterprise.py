"""Enterprise modules: Gift Cards, Store Audits, Franchise Agreements, Assets, Product Recalls."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.exceptions import NotFoundError, ValidationError
from app.models.enterprise import (
    FranchiseAgreement,
    GiftCard,
    ProductRecall,
    RetailAsset,
    StoreAudit,
)
from app.models.identity import User

router = APIRouter(prefix="/enterprise", tags=["enterprise-expansion"])


class GiftCardCreate(BaseModel):
    card_code: str | None = None
    customer_id: str | None = None
    initial_balance: Decimal = Field(gt=0)
    expires_on: date | None = None


class GiftCardRedeem(BaseModel):
    amount: Decimal = Field(gt=0)


class GiftCardRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    card_code: str
    initial_balance: Decimal
    current_balance: Decimal
    status: str


class StoreAuditCreate(BaseModel):
    branch_id: str
    audit_type: str = "compliance"
    score_pct: Decimal = Field(ge=0, le=100)
    findings: list[str] = Field(default_factory=list)


class StoreAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    branch_id: str
    audit_type: str
    audit_date: date
    score_pct: Decimal
    findings: list[str]
    status: str


class FranchiseCreate(BaseModel):
    branch_id: str
    franchisee_name: str = Field(min_length=2)
    territory: str = Field(min_length=2)
    royalty_pct: Decimal = Field(default=Decimal("5.00"), ge=0, le=50)


class FranchiseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    branch_id: str
    franchisee_name: str
    territory: str
    royalty_pct: Decimal
    is_active: bool


class AssetCreate(BaseModel):
    branch_id: str
    asset_tag: str
    name: str
    category: str = "pos_hardware"
    next_maintenance_date: date | None = None


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    branch_id: str
    asset_tag: str
    name: str
    category: str
    status: str


class RecallCreate(BaseModel):
    variant_id: str
    batch_number: str = ""
    severity: str = "high"
    reason: str
    affected_units: int = Field(default=0, ge=0)


class RecallRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    variant_id: str
    batch_number: str
    severity: str
    reason: str
    affected_units: int
    status: str


@router.post("/gift-cards", response_model=GiftCardRead, status_code=status.HTTP_201_CREATED)
async def issue_gift_card(
    payload: GiftCardCreate,
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> GiftCardRead:
    code = (payload.card_code or f"GC-{uuid4().hex[:10].upper()}").upper()
    gc = GiftCard(
        organization_id=current_user.organization_id,
        card_code=code,
        customer_id=payload.customer_id,
        initial_balance=payload.initial_balance,
        current_balance=payload.initial_balance,
        expires_on=payload.expires_on,
    )
    db.add(gc)
    await db.flush()
    return GiftCardRead.model_validate(gc)


@router.post("/gift-cards/{card_code}/redeem", response_model=GiftCardRead)
async def redeem_gift_card(
    card_code: str,
    payload: GiftCardRedeem,
    current_user: User = Depends(require_permissions("pos:operate")),
    db: AsyncSession = Depends(get_db),
) -> GiftCardRead:
    gc = (
        await db.execute(
            select(GiftCard).where(
                GiftCard.organization_id == current_user.organization_id,
                GiftCard.card_code == card_code.upper(),
            )
        )
    ).scalar_one_or_none()
    if not gc:
        raise NotFoundError("Gift card not found.")
    if gc.current_balance < payload.amount:
        raise ValidationError("Insufficient gift card balance.")
    gc.current_balance = (gc.current_balance - payload.amount).quantize(Decimal("0.01"))
    if gc.current_balance == Decimal("0.00"):
        gc.status = "depleted"
    await db.flush()
    return GiftCardRead.model_validate(gc)


@router.post("/audits", response_model=StoreAuditRead, status_code=status.HTTP_201_CREATED)
async def create_store_audit(
    payload: StoreAuditCreate,
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> StoreAuditRead:
    audit = StoreAudit(
        organization_id=current_user.organization_id,
        auditor_user_id=current_user.id,
        **payload.model_dump(),
    )
    db.add(audit)
    await db.flush()
    return StoreAuditRead.model_validate(audit)


@router.get("/audits", response_model=list[StoreAuditRead])
async def list_store_audits(
    current_user: User = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_db),
) -> list[StoreAuditRead]:
    rows = list(
        (
            await db.execute(
                select(StoreAudit)
                .where(StoreAudit.organization_id == current_user.organization_id)
                .order_by(desc(StoreAudit.audit_date))
            )
        )
        .scalars()
        .all()
    )
    return [StoreAuditRead.model_validate(r) for r in rows]


@router.post("/franchises", response_model=FranchiseRead, status_code=status.HTTP_201_CREATED)
async def create_franchise(
    payload: FranchiseCreate,
    current_user: User = Depends(require_permissions("admin:users")),
    db: AsyncSession = Depends(get_db),
) -> FranchiseRead:
    fr = FranchiseAgreement(organization_id=current_user.organization_id, **payload.model_dump())
    db.add(fr)
    await db.flush()
    return FranchiseRead.model_validate(fr)


@router.post("/assets", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
async def register_asset(
    payload: AssetCreate,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> AssetRead:
    asset = RetailAsset(organization_id=current_user.organization_id, **payload.model_dump())
    db.add(asset)
    await db.flush()
    return AssetRead.model_validate(asset)


@router.post("/recalls", response_model=RecallRead, status_code=status.HTTP_201_CREATED)
async def create_recall(
    payload: RecallCreate,
    current_user: User = Depends(require_permissions("inventory:write")),
    db: AsyncSession = Depends(get_db),
) -> RecallRead:
    rec = ProductRecall(organization_id=current_user.organization_id, **payload.model_dump())
    db.add(rec)
    await db.flush()
    return RecallRead.model_validate(rec)
