export function needsReorder(onHand: number, reorderPoint: number): boolean {
  return onHand <= reorderPoint;
}
