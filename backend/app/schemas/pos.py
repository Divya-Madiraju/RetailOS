"""Pydantic schemas for POS registers, shift sessions, checkout, receipts, and refunds."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CashRegisterCreate(BaseModel):
    branch_id: str
    warehouse_id: str
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)


class CashRegisterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    branch_id: str
    warehouse_id: str
    code: str
    name: str
    is_active: bool
    created_at: datetime


class OpenRegisterSessionRequest(BaseModel):
    register_id: str
    opening_float: Decimal = Field(default=Decimal("0.00"), ge=0)


class CloseRegisterSessionRequest(BaseModel):
    actual_counted_cash: Decimal = Field(ge=0)
    closing_notes: str = ""


class RegisterSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    register_id: str
    cashier_user_id: str
    status: str
    opening_float: Decimal
    total_cash_sales: Decimal
    total_card_sales: Decimal
    total_digital_sales: Decimal
    total_refunds: Decimal
    expected_cash: Decimal
    actual_counted_cash: Decimal | None
    variance: Decimal | None
    opened_at: datetime
    closed_at: datetime | None
    closing_notes: str


class POSCartItemInput(BaseModel):
    variant_id: str
    quantity: int = Field(ge=1)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)


class POSPaymentInput(BaseModel):
    method: Literal["cash", "card", "upi", "gift_card", "store_credit"]
    amount: Decimal = Field(gt=0)
    reference_code: str = ""


class POSCheckoutRequest(BaseModel):
    register_session_id: str
    customer_id: str | None = None
    items: list[POSCartItemInput] = Field(min_length=1)
    order_discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    payments: list[POSPaymentInput] = Field(default_factory=list)
    hold_order: bool = False
    notes: str = ""


class POSOrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    sku: str
    product_name: str
    quantity: int
    unit_price: Decimal
    discount_amount: Decimal
    tax_rate_pct: Decimal
    tax_amount: Decimal
    line_total: Decimal
    refunded_quantity: int


class POSPaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    method: str
    amount: Decimal
    reference_code: str
    status: str


class POSOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    branch_id: str
    warehouse_id: str
    register_id: str
    register_session_id: str
    cashier_user_id: str
    customer_id: str | None
    order_number: str
    receipt_number: str
    receipt_signature: str
    status: str
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    amount_paid: Decimal
    change_due: Decimal
    notes: str
    items: list[POSOrderItemRead] = Field(default_factory=list)
    payments: list[POSPaymentRead] = Field(default_factory=list)
    created_at: datetime


class POSRefundItemInput(BaseModel):
    order_item_id: str
    quantity: int = Field(ge=1)
    restock: bool = True


class POSRefundRequest(BaseModel):
    refund_method: Literal["cash", "card", "upi", "store_credit"] = "cash"
    reason: str = Field(min_length=2, max_length=255)
    items: list[POSRefundItemInput] = Field(min_length=1)
