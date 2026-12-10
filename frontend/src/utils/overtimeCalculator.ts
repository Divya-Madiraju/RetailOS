export function computeOvertimeHours(totalHours: number, regularCap = 40): number {
  return Number(Math.max(0, totalHours - regularCap).toFixed(2));
}
