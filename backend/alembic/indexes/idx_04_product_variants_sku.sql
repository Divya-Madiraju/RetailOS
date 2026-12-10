-- Query index proposal for product_variants
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_04_product_variants_sku ON product_variants (sku, is_available);
