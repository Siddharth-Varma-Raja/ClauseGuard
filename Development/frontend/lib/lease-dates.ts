import type { Analysis } from "./notice-types";

type LeaseDates = Pick<Analysis, "tenancyStart" | "termMonths"> & { tenancyEnd?: string | null };

// The day before the same date `months` later: a 12-month lease from 1 April ends on 31 March.
// A start on the 31st into a shorter month uses that month's last day, as the backend does.
export function lastDayOfTerm(startIso: string, months: number) {
  const [y, m, d] = startIso.slice(0, 10).split("-").map(Number);
  const daysInTarget = new Date(Date.UTC(y, m - 1 + months + 1, 0)).getUTCDate();
  const anniversary = Date.UTC(y, m - 1 + months, Math.min(d, daysInTarget));
  return new Date(anniversary - 24 * 60 * 60 * 1000).toISOString().slice(0, 10);
}

// The last day of the fixed term. The end date read from the lease wins. Leases checked before it
// was stored only have a start and a number of months, so for those it is worked out from them.
export function leaseEndDate(lease: LeaseDates): string | null {
  if (lease.tenancyEnd) return lease.tenancyEnd.slice(0, 10);
  const start = lease.tenancyStart?.slice(0, 10);
  return start && lease.termMonths ? lastDayOfTerm(start, lease.termMonths) : null;
}
