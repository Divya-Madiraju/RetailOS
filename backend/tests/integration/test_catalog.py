"""Integration tests for product catalog, variants, barcodes, price history, bundles, and CSV."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.integration.test_auth_rbac import register_sample_org


@pytest.mark.asyncio
async def test_catalog_crud_barcode_lookup_price_history_and_csv(client: AsyncClient) -> None:
    reg = await register_sample_org(client, "catalog-co")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # Create Category
    cat_resp = await client.post(
        "/api/v1/catalog/categories",
        headers=headers,
        json={"name": "Specialty Coffee", "slug": "specialty-coffee", "tax_category": "food"},
    )
    assert cat_resp.status_code == 201
    cat_id = cat_resp.json()["id"]

    # Create Product with 2 variants & barcodes
    prod_resp = await client.post(
        "/api/v1/catalog/products",
        headers=headers,
        json={
            "category_id": cat_id,
            "sku_prefix": "COF-ETH",
            "name": "Ethiopian Yirgacheffe Beans",
            "brand": "RoastWorks",
            "base_tax_rate_pct": "5.000",
            "variants": [
                {
                    "sku": "COF-ETH-250G",
                    "name": "250g Whole Bean",
                    "option_values": {"weight": "250g", "grind": "whole"},
                    "cost_price": "7.50",
                    "unit_price": "16.00",
                    "barcodes": [{"code": "8901001000011", "symbology": "EAN13"}],
                },
                {
                    "sku": "COF-ETH-1KG",
                    "name": "1kg Whole Bean",
                    "option_values": {"weight": "1kg", "grind": "whole"},
                    "cost_price": "24.00",
                    "unit_price": "48.00",
                    "barcodes": [{"code": "8901001000028", "symbology": "EAN13"}],
                },
            ],
        },
    )
    assert prod_resp.status_code == 201
    variants = prod_resp.json()["variants"]
    assert len(variants) == 2
    v1_id = variants[0]["id"]

    # Barcode lookup
    lookup_resp = await client.get(
        "/api/v1/catalog/variants/lookup",
        headers=headers,
        params={"code": "8901001000011"},
    )
    assert lookup_resp.status_code == 200
    assert lookup_resp.json()["sku"] == "COF-ETH-250G"

    # Update price & verify PriceHistory
    price_resp = await client.patch(
        f"/api/v1/catalog/variants/{v1_id}/price",
        headers=headers,
        json={"new_price": "18.50", "reason": "Holiday roast adjustment"},
    )
    assert price_resp.status_code == 200
    assert price_resp.json()["unit_price"] == "18.50"

    hist_resp = await client.get(
        f"/api/v1/catalog/variants/{v1_id}/price-history", headers=headers
    )
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) == 1
    assert hist_resp.json()[0]["old_price"] == "16.00"
    assert hist_resp.json()[0]["new_price"] == "18.50"

    # Bundle setup
    bundle_resp = await client.post(
        "/api/v1/catalog/products",
        headers=headers,
        json={
            "sku_prefix": "BND-MORN",
            "name": "Morning Duo Bundle",
            "is_bundle": True,
        },
    )
    assert bundle_resp.status_code == 201
    bundle_id = bundle_resp.json()["id"]
    set_bundle = await client.put(
        f"/api/v1/catalog/products/{bundle_id}/bundle-items",
        headers=headers,
        json=[{"component_variant_id": v1_id, "quantity": 2}],
    )
    assert set_bundle.status_code == 200
    assert set_bundle.json()["component_count"] == 1

    # Bulk CSV Import & Export
    csv_payload = (
        "sku_prefix,product_name,brand,variant_sku,variant_name,cost_price,unit_price,barcode\n"
        "TEA-MAT,Ceremonial Matcha,KyotoLeaf,TEA-MAT-50G,50g Tin,12.00,28.00,8901002000019\n"
    )
    imp_resp = await client.post(
        "/api/v1/catalog/import",
        headers=headers,
        json={"csv_text": csv_payload},
    )
    assert imp_resp.status_code == 200
    assert imp_resp.json()["created_products"] == 1
    assert imp_resp.json()["created_variants"] == 1

    exp_resp = await client.get("/api/v1/catalog/export", headers=headers)
    assert exp_resp.status_code == 200
    assert "TEA-MAT-50G" in exp_resp.text
