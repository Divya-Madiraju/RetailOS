"""Pydantic schemas for sales orders, returns, exchanges, and salesperson performance."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SalesOrderItemInput(BaseModel):
    variant_id: str
    quantity: int = Field(ge=1)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)


class SalesOrderCreate(BaseModel):
    branch_id: str
    warehouse_id: str
    customer_id: str | None = None
    channel: Literal["in_store", "online", "b2b", "phone"] = "online"
    notes: str = ""
    items: list[SalesOrderItemInput] = Field(min_length=1)


class SalesOrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    sku: str
    quantity: int
    unit_price: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    line_total: Decimal


class SalesOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_number: str
    branch_id: str
    warehouse_id: str
    customer_id: str | None
    salesperson_user_id: str | None
    channel: str
    status: str
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    ordered_at: datetime
    notes: str
    items: list[SalesOrderItemRead] = Field(default_factory=list)


class SalesOrderStatusUpdate(BaseModel):
    status: Literal["pending", "confirmed", "packed", "shipped", "delivered", "cancelled"]


class ReturnItemInput(BaseModel):
    variant_id: str
    quantity: int = Field(ge=1)
    condition: Literal["new_sealed", "opened_good", "damaged", "unsellable"] = "opened_good"
    restockable: bool = True
    refund_unit_amount: Decimal = Field(gt=0)


class ReturnRequestCreate(BaseModel):
    source_type: Literal["pos_order", "sales_order"] = "sales_order"
    source_order_id: str
    branch_id: str
    warehouse_id: str
    customer_id: str | None = None
    reason_category: Literal[
        "defective",
        "wrong_item",
        "size_mismatch",
        "customer_remorse",
        "expired",
        "damaged_in_transit",
    ]
    resolution_type: Literal["refund", "exchange", "store_credit"] = "refund"
    notes: str = ""
    items: list[ReturnItemInput] = Field(min_length=1)


class ReturnItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    quantity: int
    condition: str
    restockable: bool
    refund_unit_amount: Decimal


class ReturnRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    return_number: str
    source_type: str
    source_order_id: str
    branch_id: str
    warehouse_id: str
    customer_id: str | None
    status: str
    reason_category: str
    resolution_type: str
    refund_amount: Decimal
    is_suspicious: bool
    suspicious_reason: str
    notes: str
    items: list[ReturnItemRead] = Field(default_factory=list)
    created_at: datetime


class SalespersonPerformanceRow(BaseModel):
    user_id: str
    orders_count: int
    total_revenue: Decimal
    avg_order_value: Decimal


class ReturnAnalyticsSummary(BaseModel):
    total_returns: int
    approved_or_completed: int
    suspicious_count: int
    total_refund_value: Decimal
    by_reason: dict[str, int]
