export function formatCurrency(amount: number | string, currency = 'USD'): string {
  const num = typeof amount === 'string' ? Number.parseFloat(amount) || 0 : amount;
  return new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(num);
}
