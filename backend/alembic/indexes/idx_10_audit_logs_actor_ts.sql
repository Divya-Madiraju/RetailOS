-- Query index proposal for audit_logs
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_10_audit_logs_actor_ts ON audit_logs (actor_id, created_at DESC);
