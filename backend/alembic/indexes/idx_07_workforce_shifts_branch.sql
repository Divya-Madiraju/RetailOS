-- Query index proposal for workforce_shifts
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_07_workforce_shifts_branch ON workforce_shifts (branch_id, shift_date);
