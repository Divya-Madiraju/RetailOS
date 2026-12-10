"""Product catalog, category, variant, barcode, bundle, and CSV import/export endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import require_permissions
from app.core.database import get_db
from app.core.pagination import PageParams, PaginatedResponse, paginate_scalars
from app.models.catalog import Category, PriceHistory, Product, ProductVariant
from app.models.identity import User
from app.schemas.catalog import (
    BulkImportResult,
    BundleItemInput,
    CategoryCreate,
    CategoryRead,
    PriceHistoryRead,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    ProductVariantCreate,
    ProductVariantRead,
    VariantPriceUpdateRequest,
)
from app.services.catalog_service import (
    add_variant_to_product,
    configure_bundle_items,
    create_category,
    create_product,
    export_catalog_csv,
    get_product_or_404,
    import_catalog_csv,
    lookup_variant_by_code,
    update_product,
    update_variant_price,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])


class CSVImportPayload(BaseModel):
    csv_text: str


@router.get("/categories", response_model=list[CategoryRead])
async def list_categories(
    current_user: User = Depends(require_permissions("catalog:read")),
    db: AsyncSession = Depends(get_db),
) -> list[CategoryRead]:
    rows = list(
        (
            await db.execute(
                select(Category)
                .where(Category.organization_id == current_user.organization_id)
                .order_by(Category.name)
            )
        )
        .scalars()
        .all()
    )
    return [CategoryRead.model_validate(r) for r in rows]


@router.post("/categories", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
async def create_category_endpoint(
    payload: CategoryCreate,
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> CategoryRead:
    cat = await create_category(db, current_user.organization_id, payload)
    return CategoryRead.model_validate(cat)


@router.get("/products", response_model=PaginatedResponse[ProductRead])
async def list_products(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    search: str | None = None,
    category_id: str | None = None,
    lifecycle_status: str | None = None,
    current_user: User = Depends(require_permissions("catalog:read")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ProductRead]:
    params = PageParams(page=page, page_size=page_size)
    stmt = (
        select(Product)
        .where(Product.organization_id == current_user.organization_id)
        .options(selectinload(Product.variants).selectinload(ProductVariant.barcodes))
    )
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(Product.name.ilike(pattern) | Product.sku_prefix.ilike(pattern))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if lifecycle_status:
        stmt = stmt.where(Product.lifecycle_status == lifecycle_status)
    stmt = stmt.order_by(Product.created_at.desc())

    rows, total, total_pages = await paginate_scalars(db, stmt, params)
    return PaginatedResponse[ProductRead](
        items=[ProductRead.model_validate(r) for r in rows],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
    )


@router.post("/products", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
async def create_product_endpoint(
    payload: ProductCreate,
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> ProductRead:
    product = await create_product(db, current_user.organization_id, current_user.id, payload)
    return ProductRead.model_validate(product)


@router.get("/products/{product_id}", response_model=ProductRead)
async def get_product_endpoint(
    product_id: str,
    current_user: User = Depends(require_permissions("catalog:read")),
    db: AsyncSession = Depends(get_db),
) -> ProductRead:
    product = await get_product_or_404(db, current_user.organization_id, product_id)
    return ProductRead.model_validate(product)


@router.patch("/products/{product_id}", response_model=ProductRead)
async def update_product_endpoint(
    product_id: str,
    payload: ProductUpdate,
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> ProductRead:
    product = await update_product(db, current_user.organization_id, product_id, payload)
    return ProductRead.model_validate(product)


@router.post(
    "/products/{product_id}/variants",
    response_model=ProductVariantRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_variant_endpoint(
    product_id: str,
    payload: ProductVariantCreate,
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> ProductVariantRead:
    variant = await add_variant_to_product(db, current_user.organization_id, product_id, payload)
    return ProductVariantRead.model_validate(variant)


@router.get("/variants/lookup", response_model=ProductVariantRead)
async def lookup_variant_endpoint(
    code: str = Query(min_length=1),
    current_user: User = Depends(require_permissions("catalog:read")),
    db: AsyncSession = Depends(get_db),
) -> ProductVariantRead:
    variant = await lookup_variant_by_code(db, current_user.organization_id, code)
    return ProductVariantRead.model_validate(variant)


@router.patch("/variants/{variant_id}/price", response_model=ProductVariantRead)
async def update_price_endpoint(
    variant_id: str,
    payload: VariantPriceUpdateRequest,
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> ProductVariantRead:
    variant = await update_variant_price(
        db, current_user.organization_id, current_user.id, variant_id, payload
    )
    return ProductVariantRead.model_validate(variant)


@router.get("/variants/{variant_id}/price-history", response_model=list[PriceHistoryRead])
async def get_price_history(
    variant_id: str,
    current_user: User = Depends(require_permissions("catalog:read")),
    db: AsyncSession = Depends(get_db),
) -> list[PriceHistoryRead]:
    rows = list(
        (
            await db.execute(
                select(PriceHistory)
                .where(
                    PriceHistory.organization_id == current_user.organization_id,
                    PriceHistory.variant_id == variant_id,
                )
                .order_by(PriceHistory.effective_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [PriceHistoryRead.model_validate(r) for r in rows]


@router.put("/products/{product_id}/bundle-items")
async def set_bundle_items(
    product_id: str,
    items: list[BundleItemInput],
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rows = await configure_bundle_items(db, current_user.organization_id, product_id, items)
    return {"bundle_product_id": product_id, "component_count": len(rows)}


@router.post("/import", response_model=BulkImportResult)
async def bulk_import_endpoint(
    payload: CSVImportPayload,
    current_user: User = Depends(require_permissions("catalog:write")),
    db: AsyncSession = Depends(get_db),
) -> BulkImportResult:
    return await import_catalog_csv(
        db, current_user.organization_id, current_user.id, payload.csv_text
    )


@router.get("/export")
async def export_catalog_endpoint(
    current_user: User = Depends(require_permissions("catalog:read")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    csv_data = await export_catalog_csv(db, current_user.organization_id)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=retailos_catalog.csv"},
    )
