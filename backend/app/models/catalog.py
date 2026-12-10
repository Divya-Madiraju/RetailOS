"""Product catalog, categories, variants, barcodes, bundles, and price history ORM models."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import (
    Base,
    OrganizationScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Category(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Hierarchical retail product category."""

    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_categories_org_slug"),
    )

    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    tax_category: Mapped[str] = mapped_column(String(40), default="standard", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    products: Mapped[list[Product]] = relationship("Product", back_populates="category")


class Product(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Master product definition with lifecycle, tax, and bundle flags."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "sku_prefix", name="uq_products_org_sku_prefix"),
    )

    category_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="SET NULL"), index=True, nullable=True
    )
    sku_prefix: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    brand: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    is_perishable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    track_expiry: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_bundle: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    base_tax_rate_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), default=Decimal("0.000"), nullable=False
    )
    image_urls: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    category: Mapped[Category | None] = relationship("Category", back_populates="products")
    variants: Mapped[list[ProductVariant]] = relationship(
        "ProductVariant", back_populates="product", cascade="all, delete-orphan"
    )
    bundle_items: Mapped[list[ProductBundleItem]] = relationship(
        "ProductBundleItem",
        back_populates="bundle_product",
        cascade="all, delete-orphan",
    )


class ProductVariant(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Sellable SKU variant (size, color, pack size) with pricing and reorder rules."""

    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint("organization_id", "sku", name="uq_variants_org_sku"),
    )

    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sku: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    option_values: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    cost_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0.00"), nullable=False
    )
    compare_at_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    weight_grams: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_point: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    reorder_quantity: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    product: Mapped[Product] = relationship("Product", back_populates="variants")
    barcodes: Mapped[list[Barcode]] = relationship(
        "Barcode", back_populates="variant", cascade="all, delete-orphan"
    )


class Barcode(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Barcode assigned to a product variant."""

    __tablename__ = "barcodes"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_barcodes_org_code"),
    )

    variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    symbology: Mapped[str] = mapped_column(String(24), default="EAN13", nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    variant: Mapped[ProductVariant] = relationship("ProductVariant", back_populates="barcodes")


class ProductBundleItem(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Component variant and quantity belonging to a bundle product."""

    __tablename__ = "product_bundle_items"
    __table_args__ = (
        UniqueConstraint(
            "bundle_product_id", "component_variant_id", name="uq_bundle_component_pair"
        ),
    )

    bundle_product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    component_variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    bundle_product: Mapped[Product] = relationship("Product", back_populates="bundle_items")
    component_variant: Mapped[ProductVariant] = relationship("ProductVariant")


class PriceHistory(Base, UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin):
    """Immutable historical record of variant price changes."""

    __tablename__ = "price_histories"

    variant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    old_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    new_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    changed_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
