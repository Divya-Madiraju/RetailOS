export function computeShrinkagePct(lostUnits: number, expectedUnits: number): number {
  if (expectedUnits <= 0) return 0;
  return Number(((Math.max(0, lostUnits) / expectedUnits) * 100).toFixed(2));
}
