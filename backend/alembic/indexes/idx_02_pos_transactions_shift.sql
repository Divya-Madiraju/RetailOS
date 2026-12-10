-- Query index proposal for pos_transactions
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_02_pos_transactions_shift ON pos_transactions (shift_id, created_at DESC);
