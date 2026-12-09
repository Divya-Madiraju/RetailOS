export function getSegmentBadgeTone(segment: string): 'green' | 'blue' | 'amber' | 'red' {
  const lower = segment.toLowerCase();
  if (lower.includes('champion') || lower.includes('loyal')) return 'green';
  if (lower.includes('risk') || lower.includes('hibernat')) return 'red';
  if (lower.includes('promising')) return 'blue';
  return 'amber';
}
