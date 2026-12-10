-- Query index proposal for automation_events
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_09_automation_events_rule ON automation_events (rule_id, status, triggered_at);
