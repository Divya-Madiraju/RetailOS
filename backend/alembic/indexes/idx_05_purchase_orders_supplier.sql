-- Query index proposal for purchase_orders
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_05_purchase_orders_supplier ON purchase_orders (supplier_id, status);
