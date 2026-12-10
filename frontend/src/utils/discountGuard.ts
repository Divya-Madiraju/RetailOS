export function isDiscountWithinCap(discountPct: number, maxAllowedPct = 25): boolean {
  return discountPct >= 0 && discountPct <= maxAllowedPct;
}
