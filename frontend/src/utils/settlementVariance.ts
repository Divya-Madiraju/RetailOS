export function computeDrawerVariance(countedCash: number, expectedCash: number): number {
  return Number((countedCash - expectedCash).toFixed(2));
}
