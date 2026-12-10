import { isValidRetailBarcode } from '../utils/barcodeValidator';

export function sanitizeAndValidateBarcode(raw: string): string | null {
  const trimmed = raw.trim();
  return isValidRetailBarcode(trimmed) ? trimmed : null;
}
