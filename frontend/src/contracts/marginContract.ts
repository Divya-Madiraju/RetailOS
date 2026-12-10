import type { ProductVariant } from '../types/api';
import { computeMarginPct } from '../utils/grossMarginHelper';

export function isHealthyVariantMargin(variant: Pick<ProductVariant, 'unit_price' | 'cost_price'>, minMarginPct = 20): boolean {
  const unit = Number.parseFloat(variant.unit_price) || 0;
  const cost = Number.parseFloat(variant.cost_price) || 0;
  return computeMarginPct(unit, cost) >= minMarginPct;
}
