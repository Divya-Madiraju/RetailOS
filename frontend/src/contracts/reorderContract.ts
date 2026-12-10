import type { ProductVariant } from '../types/api';
import { needsReorder } from '../utils/reorderThreshold';

export function isVariantLowStock(variant: Pick<ProductVariant, 'reorder_point'>, onHand: number): boolean {
  return needsReorder(onHand, variant.reorder_point);
}
