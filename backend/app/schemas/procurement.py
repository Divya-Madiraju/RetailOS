"""Pydantic schemas for suppliers, quotations, purchase orders, receiving, and scorecards."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SupplierCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    address: str = ""
    payment_terms_days: int = Field(default=30, ge=0, le=365)
    lead_time_days: int = Field(default=7, ge=0, le=365)


class SupplierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    code: str
    name: str
    contact_name: str
    email: str
    phone: str
    address: str
    payment_terms_days: int
    lead_time_days: int
    rating_score: Decimal
    is_active: bool
    created_at: datetime


class SupplierQuotationCreate(BaseModel):
    supplier_id: str
    variant_id: str
    quoted_unit_cost: Decimal = Field(gt=0)
    min_order_qty: int = Field(default=1, ge=1)
    lead_time_days: int = Field(default=7, ge=0)
    valid_until: date | None = None


class SupplierQuotationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    supplier_id: str
    variant_id: str
    quoted_unit_cost: Decimal
    min_order_qty: int
    lead_time_days: int
    valid_until: date | None
    status: str
    created_at: datetime


class PurchaseOrderItemInput(BaseModel):
    variant_id: str
    quantity_ordered: int = Field(ge=1)
    unit_cost: Decimal = Field(gt=0)


class PurchaseOrderCreate(BaseModel):
    supplier_id: str
    warehouse_id: str
    expected_delivery_date: date | None = None
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: str = ""
    items: list[PurchaseOrderItemInput] = Field(min_length=1)


class PurchaseOrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    quantity_ordered: int
    quantity_received: int
    unit_cost: Decimal
    line_total: Decimal


class PurchaseOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    po_number: str
    supplier_id: str
    warehouse_id: str
    status: str
    expected_delivery_date: date | None
    actual_delivery_date: date | None
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    notes: str
    items: list[PurchaseOrderItemRead] = Field(default_factory=list)
    created_at: datetime


class GoodsReceiptItemInput(BaseModel):
    po_item_id: str
    quantity_received: int = Field(ge=1)
    batch_number: str | None = None
    expiry_date: date | None = None


class GoodsReceiptCreate(BaseModel):
    delivery_date: date | None = None
    notes: str = ""
    items: list[GoodsReceiptItemInput] = Field(min_length=1)


class GoodsReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    receipt_number: str
    po_id: str
    warehouse_id: str
    received_at: datetime
    notes: str


class SupplierPaymentCreate(BaseModel):
    supplier_id: str
    po_id: str | None = None
    amount: Decimal = Field(gt=0)
    payment_method: Literal["ach", "wire", "check", "card"] = "ach"
    reference_number: str = ""


class SupplierPaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    supplier_id: str
    po_id: str | None
    amount: Decimal
    payment_method: str
    reference_number: str
    paid_at: datetime


class SupplierScorecard(BaseModel):
    supplier_id: str
    supplier_code: str
    supplier_name: str
    total_orders: int
    completed_orders: int
    on_time_delivery_rate_pct: Decimal
    fulfillment_rate_pct: Decimal
    total_spend: Decimal
    total_paid: Decimal
    outstanding_balance: Decimal
    performance_score: Decimal
