"""Product catalog, variant pricing, barcode lookup, bundles, and CSV import/export service."""

from __future__ import annotations

import csv
import io
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.catalog import (
    Barcode,
    Category,
    PriceHistory,
    Product,
    ProductBundleItem,
    ProductVariant,
)
from app.schemas.catalog import (
    BulkImportResult,
    BundleItemInput,
    CategoryCreate,
    ProductCreate,
    ProductUpdate,
    ProductVariantCreate,
    VariantPriceUpdateRequest,
)
from app.services.auth_service import record_audit_log


async def create_category(db: AsyncSession, org_id: str, payload: CategoryCreate) -> Category:
    existing = (
        await db.execute(
            select(Category).where(
                Category.organization_id == org_id,
                Category.slug == payload.slug,
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Category slug '{payload.slug}' already exists.")

    cat = Category(organization_id=org_id, **payload.model_dump())
    db.add(cat)
    await db.flush()
    return cat


async def _add_variant_with_barcodes(
    db: AsyncSession,
    org_id: str,
    product_id: str,
    v_in: ProductVariantCreate,
) -> ProductVariant:
    dup_sku = (
        await db.execute(
            select(ProductVariant).where(
                ProductVariant.organization_id == org_id,
                ProductVariant.sku == v_in.sku.upper(),
            )
        )
    ).scalar_one_or_none()
    if dup_sku:
        raise ConflictError(f"Variant SKU '{v_in.sku.upper()}' already exists.")

    variant = ProductVariant(
        organization_id=org_id,
        product_id=product_id,
        sku=v_in.sku.upper(),
        name=v_in.name,
        option_values=v_in.option_values,
        cost_price=v_in.cost_price,
        unit_price=v_in.unit_price,
        compare_at_price=v_in.compare_at_price,
        weight_grams=v_in.weight_grams,
        reorder_point=v_in.reorder_point,
        reorder_quantity=v_in.reorder_quantity,
    )
    db.add(variant)
    await db.flush()

    for b in v_in.barcodes:
        dup_code = (
            await db.execute(
                select(Barcode).where(
                    Barcode.organization_id == org_id,
                    Barcode.code == b.code,
                )
            )
        ).scalar_one_or_none()
        if dup_code:
            raise ConflictError(f"Barcode '{b.code}' is already assigned.")
        db.add(
            Barcode(
                organization_id=org_id,
                variant_id=variant.id,
                code=b.code,
                symbology=b.symbology,
                is_primary=b.is_primary,
            )
        )
    await db.flush()
    return variant


async def create_product(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    payload: ProductCreate,
) -> Product:
    existing = (
        await db.execute(
            select(Product).where(
                Product.organization_id == org_id,
                Product.sku_prefix == payload.sku_prefix.upper(),
            )
        )
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Product SKU prefix '{payload.sku_prefix.upper()}' already exists.")

    product = Product(
        organization_id=org_id,
        category_id=payload.category_id,
        sku_prefix=payload.sku_prefix.upper(),
        name=payload.name,
        brand=payload.brand,
        description=payload.description,
        lifecycle_status=payload.lifecycle_status,
        is_perishable=payload.is_perishable,
        track_expiry=payload.track_expiry,
        is_bundle=payload.is_bundle,
        base_tax_rate_pct=payload.base_tax_rate_pct,
        image_urls=payload.image_urls,
        attributes=payload.attributes,
    )
    db.add(product)
    await db.flush()

    for v_in in payload.variants:
        await _add_variant_with_barcodes(db, org_id, product.id, v_in)

    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="product.created",
        resource_type="product",
        resource_id=product.id,
        details={"sku_prefix": product.sku_prefix},
    )
    return await get_product_or_404(db, org_id, product.id)


async def get_product_or_404(db: AsyncSession, org_id: str, product_id: str) -> Product:
    stmt = (
        select(Product)
        .where(Product.id == product_id, Product.organization_id == org_id)
        .options(selectinload(Product.variants).selectinload(ProductVariant.barcodes))
    )
    product = (await db.execute(stmt)).scalar_one_or_none()
    if not product:
        raise NotFoundError("Product not found.")
    return product


async def update_product(
    db: AsyncSession,
    org_id: str,
    product_id: str,
    payload: ProductUpdate,
) -> Product:
    product = await get_product_or_404(db, org_id, product_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    await db.flush()
    return await get_product_or_404(db, org_id, product.id)


async def add_variant_to_product(
    db: AsyncSession,
    org_id: str,
    product_id: str,
    payload: ProductVariantCreate,
) -> ProductVariant:
    await get_product_or_404(db, org_id, product_id)
    variant = await _add_variant_with_barcodes(db, org_id, product_id, payload)
    stmt = (
        select(ProductVariant)
        .where(ProductVariant.id == variant.id)
        .options(selectinload(ProductVariant.barcodes))
    )
    return (await db.execute(stmt)).scalar_one()


async def lookup_variant_by_code(db: AsyncSession, org_id: str, query: str) -> ProductVariant:
    """Lookup a variant by exact barcode or SKU."""
    barcode_row = (
        await db.execute(
            select(Barcode).where(
                Barcode.organization_id == org_id,
                Barcode.code == query.strip(),
            )
        )
    ).scalar_one_or_none()
    if barcode_row:
        stmt = (
            select(ProductVariant)
            .where(ProductVariant.id == barcode_row.variant_id)
            .options(selectinload(ProductVariant.barcodes))
        )
        return (await db.execute(stmt)).scalar_one()

    stmt = (
        select(ProductVariant)
        .where(
            ProductVariant.organization_id == org_id,
            ProductVariant.sku == query.strip().upper(),
        )
        .options(selectinload(ProductVariant.barcodes))
    )
    variant = (await db.execute(stmt)).scalar_one_or_none()
    if not variant:
        raise NotFoundError(f"No product variant found for code '{query}'.")
    return variant


async def update_variant_price(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    variant_id: str,
    payload: VariantPriceUpdateRequest,
) -> ProductVariant:
    variant = (
        await db.execute(
            select(ProductVariant)
            .where(ProductVariant.id == variant_id, ProductVariant.organization_id == org_id)
            .options(selectinload(ProductVariant.barcodes))
        )
    ).scalar_one_or_none()
    if not variant:
        raise NotFoundError("Product variant not found.")

    old_price = variant.unit_price
    if old_price != payload.new_price:
        variant.unit_price = payload.new_price
        db.add(
            PriceHistory(
                organization_id=org_id,
                variant_id=variant.id,
                old_price=old_price,
                new_price=payload.new_price,
                changed_by_user_id=actor_id,
                reason=payload.reason,
            )
        )
        await db.flush()
    return variant


async def configure_bundle_items(
    db: AsyncSession,
    org_id: str,
    bundle_product_id: str,
    items: list[BundleItemInput],
) -> list[ProductBundleItem]:
    product = await get_product_or_404(db, org_id, bundle_product_id)
    if not product.is_bundle:
        raise ValidationError("Target product is not marked as a bundle.")

    existing = list(
        (
            await db.execute(
                select(ProductBundleItem).where(
                    ProductBundleItem.bundle_product_id == bundle_product_id
                )
            )
        )
        .scalars()
        .all()
    )
    for row in existing:
        await db.delete(row)
    await db.flush()

    created: list[ProductBundleItem] = []
    for item in items:
        comp = (
            await db.execute(
                select(ProductVariant).where(
                    ProductVariant.id == item.component_variant_id,
                    ProductVariant.organization_id == org_id,
                )
            )
        ).scalar_one_or_none()
        if not comp:
            raise NotFoundError(f"Component variant '{item.component_variant_id}' not found.")
        row = ProductBundleItem(
            organization_id=org_id,
            bundle_product_id=bundle_product_id,
            component_variant_id=item.component_variant_id,
            quantity=item.quantity,
        )
        db.add(row)
        created.append(row)
    await db.flush()
    return created


async def import_catalog_csv(
    db: AsyncSession,
    org_id: str,
    actor_id: str,
    csv_text: str,
) -> BulkImportResult:
    """Import products and variants from CSV with columns:
    sku_prefix,product_name,brand,variant_sku,variant_name,cost_price,unit_price,barcode
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    created_products = 0
    created_variants = 0
    errors: list[str] = []

    for idx, row in enumerate(reader, start=2):
        try:
            prefix = (row.get("sku_prefix") or "").strip().upper()
            v_sku = (row.get("variant_sku") or "").strip().upper()
            if not prefix or not v_sku:
                raise ValueError("sku_prefix and variant_sku are required")

            product = (
                await db.execute(
                    select(Product).where(
                        Product.organization_id == org_id,
                        Product.sku_prefix == prefix,
                    )
                )
            ).scalar_one_or_none()
            if not product:
                product = Product(
                    organization_id=org_id,
                    sku_prefix=prefix,
                    name=(row.get("product_name") or prefix).strip(),
                    brand=(row.get("brand") or "").strip(),
                )
                db.add(product)
                await db.flush()
                created_products += 1

            barcodes = []
            bc = (row.get("barcode") or "").strip()
            if bc:
                barcodes.append({"code": bc, "symbology": "EAN13", "is_primary": True})

            await _add_variant_with_barcodes(
                db,
                org_id,
                product.id,
                ProductVariantCreate(
                    sku=v_sku,
                    name=(row.get("variant_name") or v_sku).strip(),
                    cost_price=Decimal(row.get("cost_price") or "0"),
                    unit_price=Decimal(row.get("unit_price") or "0"),
                    barcodes=barcodes,
                ),
            )
            created_variants += 1
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    await record_audit_log(
        db,
        organization_id=org_id,
        actor_user_id=actor_id,
        action="catalog.bulk_import",
        resource_type="product",
        details={
            "created_products": created_products,
            "created_variants": created_variants,
            "error_count": len(errors),
        },
    )
    return BulkImportResult(
        created_products=created_products,
        created_variants=created_variants,
        errors=errors,
    )


async def export_catalog_csv(db: AsyncSession, org_id: str) -> str:
    """Export all organization products and variants as CSV text."""
    stmt = (
        select(Product)
        .where(Product.organization_id == org_id)
        .options(selectinload(Product.variants).selectinload(ProductVariant.barcodes))
        .order_by(Product.sku_prefix)
    )
    products = list((await db.execute(stmt)).scalars().all())
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "sku_prefix",
            "product_name",
            "brand",
            "lifecycle_status",
            "variant_sku",
            "variant_name",
            "cost_price",
            "unit_price",
            "barcode",
        ]
    )
    for p in products:
        for v in p.variants:
            primary_bc = next((b.code for b in v.barcodes if b.is_primary), "")
            writer.writerow(
                [
                    p.sku_prefix,
                    p.name,
                    p.brand,
                    p.lifecycle_status,
                    v.sku,
                    v.name,
                    str(v.cost_price),
                    str(v.unit_price),
                    primary_bc,
                ]
            )
    return buf.getvalue()
