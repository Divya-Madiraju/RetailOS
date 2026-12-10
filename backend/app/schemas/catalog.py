"""Pydantic schemas for categories, products, variants, barcodes, bundles, and price history."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    parent_id: str | None = None
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    description: str = ""
    tax_category: str = "standard"


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    parent_id: str | None
    name: str
    slug: str
    description: str
    tax_category: str
    is_active: bool
    created_at: datetime


class BarcodeCreate(BaseModel):
    code: str = Field(min_length=4, max_length=64)
    symbology: Literal["EAN13", "UPC", "CODE128", "QR"] = "EAN13"
    is_primary: bool = True


class BarcodeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    code: str
    symbology: str
    is_primary: bool


class ProductVariantCreate(BaseModel):
    sku: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    option_values: dict[str, str] = Field(default_factory=dict)
    cost_price: Decimal = Field(ge=0)
    unit_price: Decimal = Field(ge=0)
    compare_at_price: Decimal | None = Field(default=None, ge=0)
    weight_grams: int = Field(default=0, ge=0)
    reorder_point: int = Field(default=10, ge=0)
    reorder_quantity: int = Field(default=50, ge=1)
    barcodes: list[BarcodeCreate] = Field(default_factory=list)


class ProductVariantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    sku: str
    name: str
    option_values: dict[str, str]
    cost_price: Decimal
    unit_price: Decimal
    compare_at_price: Decimal | None
    weight_grams: int
    reorder_point: int
    reorder_quantity: int
    is_available: bool
    barcodes: list[BarcodeRead] = Field(default_factory=list)


class ProductCreate(BaseModel):
    category_id: str | None = None
    sku_prefix: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=200)
    brand: str = ""
    description: str = ""
    lifecycle_status: Literal["draft", "active", "seasonal", "discontinued"] = "active"
    is_perishable: bool = False
    track_expiry: bool = False
    is_bundle: bool = False
    base_tax_rate_pct: Decimal = Field(default=Decimal("0.000"), ge=0, le=50)
    image_urls: list[str] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)
    variants: list[ProductVariantCreate] = Field(default_factory=list)


class ProductUpdate(BaseModel):
    category_id: str | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    brand: str | None = None
    description: str | None = None
    lifecycle_status: Literal["draft", "active", "seasonal", "discontinued"] | None = None
    base_tax_rate_pct: Decimal | None = Field(default=None, ge=0, le=50)


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    category_id: str | None
    sku_prefix: str
    name: str
    brand: str
    description: str
    lifecycle_status: str
    is_perishable: bool
    track_expiry: bool
    is_bundle: bool
    base_tax_rate_pct: Decimal
    image_urls: list[str]
    attributes: dict[str, Any]
    variants: list[ProductVariantRead] = Field(default_factory=list)
    created_at: datetime


class VariantPriceUpdateRequest(BaseModel):
    new_price: Decimal = Field(ge=0)
    reason: str = Field(default="Manual price update", max_length=255)


class PriceHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    old_price: Decimal
    new_price: Decimal
    changed_by_user_id: str | None
    reason: str
    effective_at: datetime


class BundleItemInput(BaseModel):
    component_variant_id: str
    quantity: int = Field(ge=1)


class BulkImportResult(BaseModel):
    created_products: int
    created_variants: int
    errors: list[str] = Field(default_factory=list)
