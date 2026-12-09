import type { StoreBranch } from '../types/api';

export function formatBranchTitle(branch: Pick<StoreBranch, 'code' | 'name'>): string {
  return `[${branch.code}] ${branch.name}`;
}
