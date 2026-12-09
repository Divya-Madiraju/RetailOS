export function computeRevenuePerSqft(netRevenue: number, sqft: number): number {
  if (sqft <= 0) return 0;
  return Number((netRevenue / sqft).toFixed(2));
}
