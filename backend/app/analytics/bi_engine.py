"""Business Intelligence analytics: ABC/XYZ performance, EOQ/safety stock, and XLSX export."""

from __future__ import annotations

import io
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.catalog import Product, ProductVariant
from app.models.inventory import InventoryBalance, StockMovement
from app.models.pos import POSOrder, POSOrderItem
from app.models.sales import ReturnRequest, SalesOrder, SalesOrderItem


async def compute_product_performance(db: AsyncSession, org_id: str) -> list[dict]:
    """Compute ABC revenue classification, margin, return count, and profitability per SKU."""
    variants = list(
        (
            await db.execute(
                select(ProductVariant, Product)
                .join(Product, ProductVariant.product_id == Product.id)
                .where(ProductVariant.organization_id == org_id)
            )
        ).all()
    )
    pos_items = list(
        (
            await db.execute(
                select(POSOrderItem)
                .join(POSOrder, POSOrderItem.order_id == POSOrder.id)
                .where(POSOrder.organization_id == org_id, POSOrder.status != "cancelled")
            )
        )
        .scalars()
        .all()
    )
    so_items = list(
        (
            await db.execute(
                select(SalesOrderItem)
                .join(SalesOrder, SalesOrderItem.order_id == SalesOrder.id)
                .where(SalesOrder.organization_id == org_id, SalesOrder.status != "cancelled")
            )
        )
        .scalars()
        .all()
    )

    rev_by_v: dict[str, float] = defaultdict(float)
    qty_by_v: dict[str, int] = defaultdict(int)
    refund_qty_by_v: dict[str, int] = defaultdict(int)

    for it in pos_items:
        net_qty = max(0, it.quantity - it.refunded_quantity)
        qty_by_v[it.variant_id] += net_qty
        refund_qty_by_v[it.variant_id] += it.refunded_quantity
        rev_by_v[it.variant_id] += float(it.unit_price) * net_qty - float(it.discount_amount)

    for it in so_items:
        qty_by_v[it.variant_id] += it.quantity
        rev_by_v[it.variant_id] += float(it.unit_price) * it.quantity - float(it.discount_amount)

    rows: list[dict] = []
    total_rev = sum(rev_by_v.values())
    for variant, product in variants:
        units = qty_by_v.get(variant.id, 0)
        revenue = round(rev_by_v.get(variant.id, 0.0), 2)
        cogs = round(float(variant.cost_price) * units, 2)
        profit = round(revenue - cogs, 2)
        margin_pct = round((profit / revenue * 100.0) if revenue > 0 else 0.0, 2)
        rows.append(
            {
                "variant_id": variant.id,
                "sku": variant.sku,
                "product_name": f"{product.name} - {variant.name}",
                "units_sold": units,
                "refunded_units": refund_qty_by_v.get(variant.id, 0),
                "revenue": revenue,
                "cogs": cogs,
                "gross_profit": profit,
                "gross_margin_pct": margin_pct,
                "is_loss_making": profit < 0,
            }
        )

    rows.sort(key=lambda r: r["revenue"], reverse=True)
    cum_share = 0.0
    for row in rows:
        share = (row["revenue"] / total_rev) if total_rev > 0 else 0.0
        if row["revenue"] <= 0:
            row["abc_class"] = "C"
        elif cum_share < 0.80:
            row["abc_class"] = "A"
        elif cum_share < 0.95:
            row["abc_class"] = "B"
        else:
            row["abc_class"] = "C"
        cum_share += share
    return rows


async def compute_inventory_optimization(
    db: AsyncSession,
    org_id: str,
    lead_time_days: int = 7,
    service_level_z: float = 1.65,
    holding_cost_rate: float = 0.20,
    order_cost: float = 25.0,
) -> list[dict]:
    """Compute safety stock, reorder point, EOQ, days-of-supply, and carrying cost per SKU."""
    balances = list(
        (
            await db.execute(
                select(InventoryBalance, ProductVariant)
                .join(ProductVariant, InventoryBalance.variant_id == ProductVariant.id)
                .where(InventoryBalance.organization_id == org_id)
            )
        ).all()
    )
    since = date.today() - timedelta(days=30)
    movements = list(
        (
            await db.execute(
                select(StockMovement).where(
                    StockMovement.organization_id == org_id,
                    StockMovement.movement_type == "sale",
                )
            )
        )
        .scalars()
        .all()
    )

    daily_sales: dict[str, dict[date, int]] = defaultdict(lambda: defaultdict(int))
    for mv in movements:
        if mv.created_at.date() >= since:
            daily_sales[mv.variant_id][mv.created_at.date()] += abs(mv.quantity_delta)

    recommendations: list[dict] = []
    for bal, variant in balances:
        day_map = daily_sales.get(variant.id, {})
        series = np.array(
            [day_map.get(since + timedelta(days=i), 0) for i in range(30)], dtype=float
        )
        avg_daily = float(np.mean(series))
        std_daily = float(np.std(series))

        safety_stock = int(np.ceil(service_level_z * std_daily * np.sqrt(max(1, lead_time_days))))
        suggested_rop = int(np.ceil(avg_daily * lead_time_days + safety_stock))
        annual_demand = avg_daily * 365.0
        unit_cost = float(bal.avg_unit_cost if bal.avg_unit_cost > 0 else variant.cost_price)
        annual_holding = max(0.01, unit_cost * holding_cost_rate)
        eoq = (
            int(np.ceil(np.sqrt((2.0 * annual_demand * order_cost) / annual_holding)))
            if annual_demand > 0
            else 0
        )
        days_of_supply = round(bal.quantity_on_hand / avg_daily, 1) if avg_daily > 0 else 999.0
        annual_carrying_cost = round(bal.quantity_on_hand * annual_holding, 2)

        rop_threshold = max(suggested_rop, variant.reorder_point)
        recommendations.append(
            {
                "warehouse_id": bal.warehouse_id,
                "variant_id": variant.id,
                "sku": variant.sku,
                "on_hand": bal.quantity_on_hand,
                "avg_daily_demand": round(avg_daily, 2),
                "safety_stock": safety_stock,
                "suggested_reorder_point": suggested_rop,
                "economic_order_qty": eoq,
                "days_of_supply": days_of_supply,
                "annual_carrying_cost": annual_carrying_cost,
                "reorder_recommended": bal.quantity_on_hand <= rop_threshold,
            }
        )
    return sorted(
        recommendations, key=lambda r: (not r["reorder_recommended"], r["days_of_supply"])
    )


async def gather_daily_sales_series(db: AsyncSession, org_id: str) -> list[tuple[date, float]]:
    """Aggregate daily units sold across POS and Sales orders for forecasting."""
    pos_orders = list(
        (
            await db.execute(
                select(POSOrder)
                .where(POSOrder.organization_id == org_id, POSOrder.status != "cancelled")
                .options(selectinload(POSOrder.items))
            )
        )
        .scalars()
        .all()
    )
    sales_orders = list(
        (
            await db.execute(
                select(SalesOrder)
                .where(SalesOrder.organization_id == org_id, SalesOrder.status != "cancelled")
                .options(selectinload(SalesOrder.items))
            )
        )
        .scalars()
        .all()
    )

    by_day: dict[date, float] = defaultdict(float)
    for po in pos_orders:
        d = po.created_at.date()
        by_day[d] += sum(max(0, it.quantity - it.refunded_quantity) for it in po.items)
    for so in sales_orders:
        d = so.ordered_at.date()
        by_day[d] += sum(it.quantity for it in so.items)
    return sorted(by_day.items(), key=lambda kv: kv[0])


def build_excel_report(title: str, headers: list[str], rows: list[list]) -> bytes:
    """Export tabular BI report into an Excel (.xlsx) byte stream."""
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append(headers)
    for row in rows:
        ws.append([float(v) if isinstance(v, Decimal) else v for v in row])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def build_transaction_fraud_inputs(db: AsyncSession, org_id: str) -> list[dict]:
    """Assemble transaction feature vectors from POSOrders and ReturnRequests."""
    orders = list(
        (
            await db.execute(
                select(POSOrder)
                .where(POSOrder.organization_id == org_id)
                .options(selectinload(POSOrder.items))
                .order_by(POSOrder.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    seen_recent: dict[tuple[str, str], object] = {}
    txs: list[dict] = []
    for o in orders:
        subtotal = float(o.subtotal) if o.subtotal > 0 else 1.0
        disc_ratio = float(o.discount_total) / subtotal
        total_qty = sum(it.quantity for it in o.items)
        ref_qty = sum(it.refunded_quantity for it in o.items)
        ref_ratio = (ref_qty / total_qty) if total_qty > 0 else 0.0

        key = (o.cashier_user_id, str(o.grand_total))
        dup_hit = False
        if key in seen_recent:
            delta = (o.created_at - seen_recent[key]).total_seconds()
            if 0 <= delta <= 60:
                dup_hit = True
        seen_recent[key] = o.created_at

        txs.append(
            {
                "entity_type": "pos_order",
                "entity_id": o.id,
                "reference_number": o.order_number,
                "grand_total": float(o.grand_total),
                "discount_ratio": disc_ratio,
                "item_count": len(o.items),
                "refund_ratio": ref_ratio,
                "duplicate_window_hit": dup_hit,
            }
        )

    returns = list(
        (
            await db.execute(
                select(ReturnRequest).where(
                    ReturnRequest.organization_id == org_id,
                    ReturnRequest.is_suspicious.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    for r in returns:
        txs.append(
            {
                "entity_type": "return_request",
                "entity_id": r.id,
                "reference_number": r.return_number,
                "grand_total": float(r.refund_amount),
                "discount_ratio": 0.0,
                "item_count": 1,
                "refund_ratio": 1.0,
                "duplicate_window_hit": False,
            }
        )
    return txs
