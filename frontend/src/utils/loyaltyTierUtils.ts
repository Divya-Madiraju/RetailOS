export type LoyaltyTier = 'Bronze' | 'Silver' | 'Gold' | 'Platinum';

export function resolveLoyaltyTier(lifetimeSpend: number): LoyaltyTier {
  if (lifetimeSpend >= 5000) return 'Platinum';
  if (lifetimeSpend >= 2000) return 'Gold';
  if (lifetimeSpend >= 500) return 'Silver';
  return 'Bronze';
}
