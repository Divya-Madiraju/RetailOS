export function computePosLineTotal(unitPrice: number, qty: number, taxRatePct: number): { subtotal: number; tax: number; total: number } {
  const subtotal = Number((Math.max(0, unitPrice) * Math.max(0, qty)).toFixed(2));
  const tax = Number((subtotal * (Math.max(0, taxRatePct) / 100)).toFixed(2));
  return { subtotal, tax, total: Number((subtotal + tax).toFixed(2)) };
}
