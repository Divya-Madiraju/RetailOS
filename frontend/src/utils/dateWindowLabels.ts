export type ReportWindow = '7d' | '30d' | '90d' | '365d';

export const REPORT_WINDOW_LABELS: Record<ReportWindow, string> = {
  '7d': 'Last 7 Days',
  '30d': 'Last 30 Days',
  '90d': 'Last Quarter',
  '365d': 'Last 12 Months',
};
