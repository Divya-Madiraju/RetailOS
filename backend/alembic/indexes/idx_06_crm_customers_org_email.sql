-- Query index proposal for crm_customers
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_06_crm_customers_org_email ON crm_customers (organization_id, email);
