-- Query index proposal for finance_invoices
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_08_finance_invoices_status ON finance_invoices (organization_id, status, due_date);
