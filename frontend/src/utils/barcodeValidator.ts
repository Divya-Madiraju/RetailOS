export function isValidRetailBarcode(code: string): boolean {
  const cleaned = code.trim();
  return /^\d{12,13}$/.test(cleaned) || /^\d{8}$/.test(cleaned);
}
