/** Display helpers shared by list and detail pages. */

/** Money is stored as integer minor units (1/100 of the major unit for all
supported currencies, documented in ADR 0007). */
export function formatCost(minor: number | null, currency: string | null): string {
  if (minor === null || minor === undefined) return "—";
  const major = minor / 100;
  const text = major.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return currency ? `${currency} ${text}` : text;
}

/** Fresh idempotency key per submission attempt; reused only for retries of
the SAME payload (ADR 0008). */
export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `key-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
