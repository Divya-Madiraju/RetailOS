export function hasSufficientLeave(remainingDays: number, requestedDays: number): boolean {
  return requestedDays > 0 && remainingDays >= requestedDays;
}
