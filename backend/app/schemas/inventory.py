"""Pydantic schemas for warehouses, stock balances, movements, transfers, and reconciliation."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class WarehouseCreate(BaseModel):
    branch_id: str | None = None
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    warehouse_type: Literal["store_backroom", "distribution_center", "cold_storage"] = (
        "store_backroom"
    )
    address: str = ""
    capacity_units: int = Field(default=100000, ge=1)


class WarehouseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    branch_id: str | None
    code: str
    name: str
    warehouse_type: str
    address: str
    capacity_units: int
    is_active: bool
    created_at: datetime


class StockAdjustRequest(BaseModel):
    warehouse_id: str
    variant_id: str
    quantity_delta: int = Field(ne=0)
    movement_type: Literal["receive", "adjustment", "damage", "return"] = "adjustment"
    unit_cost: Decimal | None = Field(default=None, ge=0)
    batch_number: str | None = None
    expiry_date: date | None = None
    notes: str = ""


class InventoryBalanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    warehouse_id: str
    variant_id: str
    quantity_on_hand: int
    quantity_reserved: int
    quantity_available: int
    overstock_threshold: int
    avg_unit_cost: Decimal
    last_counted_at: datetime | None


class StockMovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    warehouse_id: str
    variant_id: str
    movement_type: str
    quantity_delta: int
    balance_after: int
    unit_cost: Decimal
    reference_type: str
    reference_id: str | None
    notes: str
    created_at: datetime


class StockBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    warehouse_id: str
    variant_id: str
    batch_number: str
    expiry_date: date | None
    quantity_remaining: int
    unit_cost: Decimal
    received_at: datetime


class TransferItemInput(BaseModel):
    variant_id: str
    quantity_requested: int = Field(ge=1)


class StockTransferCreate(BaseModel):
    from_warehouse_id: str
    to_warehouse_id: str
    notes: str = ""
    items: list[TransferItemInput] = Field(min_length=1)


class StockTransferItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    quantity_requested: int
    quantity_received: int


class StockTransferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    transfer_number: str
    from_warehouse_id: str
    to_warehouse_id: str
    status: str
    dispatched_at: datetime | None
    received_at: datetime | None
    notes: str
    items: list[StockTransferItemRead] = Field(default_factory=list)
    created_at: datetime


class ReconciliationCountInput(BaseModel):
    variant_id: str
    counted_quantity: int = Field(ge=0)


class InventoryReconciliationCreate(BaseModel):
    warehouse_id: str
    notes: str = ""
    counts: list[ReconciliationCountInput] = Field(min_length=1)


class ReconciliationLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    variant_id: str
    system_quantity: int
    counted_quantity: int
    variance_quantity: int
    variance_value: Decimal


class InventoryReconciliationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    warehouse_id: str
    status: str
    total_variance_units: int
    total_variance_value: Decimal
    notes: str
    lines: list[ReconciliationLineRead] = Field(default_factory=list)
    created_at: datetime


class InventoryAlertItem(BaseModel):
    alert_type: Literal["low_stock", "overstock", "expiring_soon"]
    warehouse_id: str
    variant_id: str
    sku: str
    product_name: str
    quantity_on_hand: int
    threshold_or_days: int
    detail: str


class InventoryValuationSummary(BaseModel):
    total_skus: int
    total_units: int
    total_cost_value: Decimal
    total_retail_value: Decimal
    potential_gross_margin: Decimal
