export function computeMarginPct(unitPrice: number, costPrice: number): number {
  if (unitPrice <= 0) return 0;
  return Number((((unitPrice - costPrice) / unitPrice) * 100).toFixed(2));
}
