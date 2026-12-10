export function computeShiftHours(startIso: string, endIso: string): number {
  const diff = Date.parse(endIso) - Date.parse(startIso);
  return diff > 0 ? Number((diff / 3600000).toFixed(2)) : 0;
}
