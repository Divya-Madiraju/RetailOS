export function formatReceiptNumber(branchCode: string, seq: number): string {
  return `RCP-${branchCode.toUpperCase()}-${String(seq).padStart(6, '0')}`;
}
