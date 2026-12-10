-- Query index proposal for sales_orders
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_01_sales_orders_branch_ts ON sales_orders (branch_id, created_at DESC);
