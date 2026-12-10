import type { BranchComparisonRow } from '../types/api';
import { formatCurrency } from '../utils/currencyFormat';

export function formatBranchNetRevenue(row: Pick<BranchComparisonRow, 'total_net_revenue'>): string {
  return formatCurrency(row.total_net_revenue);
}
