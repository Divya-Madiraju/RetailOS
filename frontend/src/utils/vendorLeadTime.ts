export function computeExpectedDeliveryIso(orderDateIso: string, leadTimeDays: number): string {
  const ms = Date.parse(orderDateIso) + Math.max(0, leadTimeDays) * 86400000;
  return new Date(ms).toISOString().slice(0, 10);
}
