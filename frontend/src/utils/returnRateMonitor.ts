export function isAbnormalReturnRate(returned: number, sold: number, threshold = 0.2): boolean {
  if (sold <= 0) return false;
  return returned / sold >= threshold;
}
