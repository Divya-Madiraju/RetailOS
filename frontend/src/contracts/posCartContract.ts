import { computePosLineTotal } from '../utils/posCartCalculator';

export function validatePosCartItem(unitPrice: number, qty: number, taxPct: number): boolean {
  const res = computePosLineTotal(unitPrice, qty, taxPct);
  return res.total >= res.subtotal && res.subtotal >= 0;
}
