-- Query index proposal for inventory_levels
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_03_inventory_branch_variant ON inventory_levels (branch_id, variant_id);
