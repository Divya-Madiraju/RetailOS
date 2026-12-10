"""Synthetic retail dataset generator for RetailOS development and QA testing.

Clearly marks all generated records as SYNTHETIC_TEST_DATA so they are never
mistaken for production business records.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.database import AsyncSessionLocal, init_db
from app.schemas.catalog import CategoryCreate, ProductCreate, ProductVariantCreate
from app.schemas.crm import CustomerCreate
from app.schemas.identity import OrganizationRegisterRequest
from app.schemas.inventory import StockAdjustRequest, WarehouseCreate
from app.schemas.store import BranchMetricSnapshotCreate, RegionCreate, StoreBranchCreate
from app.services.auth_service import register_organization
from app.services.catalog_service import create_category, create_product
from app.services.crm_service import create_customer
from app.services.inventory_service import adjust_stock, create_warehouse
from app.services.store_service import (
    create_branch,
    create_region,
    upsert_branch_metric_snapshot,
)


async def seed_synthetic_retail_environment() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        reg = await register_organization(
            db,
            OrganizationRegisterRequest(
                organization_name="RetailOS Demo (SYNTHETIC_TEST_DATA)",
                organization_slug="retailos-demo",
                default_currency="USD",
                timezone="UTC",
                admin_email="demo@retailos.local",
                admin_full_name="Demo Operations Lead",
                admin_password="DemoPassword#2026",
            ),
        )
        org_id = reg.user.organization_id
        actor_id = reg.user.id

        region = await create_region(
            db,
            org_id,
            actor_id,
            RegionCreate(code="NA-WEST", name="North America West", country="US"),
        )
        b1 = await create_branch(
            db,
            org_id,
            actor_id,
            StoreBranchCreate(
                region_id=region.id,
                code="SFO-01",
                name="San Francisco Flagship",
                store_type="flagship",
                city="San Francisco",
                state="CA",
                floor_area_sqft=4800,
            ),
        )
        wh1 = await create_warehouse(
            db,
            org_id,
            WarehouseCreate(
                branch_id=b1.id,
                code="SFO-WH1",
                name="San Francisco Backroom",
                warehouse_type="store_backroom",
            ),
        )
        cat = await create_category(
            db,
            org_id,
            CategoryCreate(name="Specialty Beverages", slug="specialty-beverages"),
        )
        prod = await create_product(
            db,
            org_id,
            actor_id,
            ProductCreate(
                category_id=cat.id,
                sku_prefix="SYN-COF",
                name="Synthetic Single-Origin Roast",
                brand="DemoRoast",
                base_tax_rate_pct=Decimal("8.250"),
                variants=[
                    ProductVariantCreate(
                        sku="SYN-COF-250",
                        name="250g Bag",
                        cost_price=Decimal("8.00"),
                        unit_price=Decimal("18.00"),
                        reorder_point=15,
                    )
                ],
            ),
        )
        await adjust_stock(
            db,
            org_id,
            actor_id,
            StockAdjustRequest(
                warehouse_id=wh1.id,
                variant_id=prod.variants[0].id,
                quantity_delta=120,
                movement_type="receive",
                unit_cost=Decimal("8.00"),
                notes="SYNTHETIC_TEST_DATA initial seed",
            ),
        )
        await create_customer(
            db,
            org_id,
            CustomerCreate(
                full_name="Synthetic VIP Customer",
                email="vip.synthetic@example.com",
            ),
        )
        for day_offset in range(14):
            d = date.today() - timedelta(days=13 - day_offset)
            await upsert_branch_metric_snapshot(
                db,
                org_id,
                b1.id,
                BranchMetricSnapshotCreate(
                    metric_date=d,
                    gross_revenue=Decimal("4200.00") + Decimal(day_offset * 120),
                    net_revenue=Decimal("3950.00") + Decimal(day_offset * 110),
                    transaction_count=85 + day_offset * 2,
                    units_sold=210 + day_offset * 5,
                    footfall_count=310 + day_offset * 4,
                    operating_cost=Decimal("1100.00"),
                ),
            )
        await db.commit()
    print("Seeded SYNTHETIC_TEST_DATA for organization 'retailos-demo'.")


if __name__ == "__main__":
    asyncio.run(seed_synthetic_retail_environment())
