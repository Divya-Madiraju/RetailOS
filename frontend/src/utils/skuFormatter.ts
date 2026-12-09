export function normalizeSku(prefix: string, variantCode: string): string {
  return `${prefix.trim().toUpperCase()}-${variantCode.trim().toUpperCase()}`;
}
