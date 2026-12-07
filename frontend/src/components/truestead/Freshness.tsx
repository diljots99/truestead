import { Clock } from "lucide-react";

import { displayDate } from "@/lib/dates";

/** Figures older than this many days are called stale (F07 FR-008). */
export const STALE_AFTER_DAYS = 35;

/** Whole days between two YYYY-MM-DD dates (UTC arithmetic, so no daylight-saving drift). */
export function daysBetween(fromIso: string, toIso: string): number {
  return Math.round((Date.parse(toIso) - Date.parse(fromIso)) / 86_400_000);
}

/**
 * "As of 30 Nov 2026" line that every figure screen shows. Past 35 days it also says the figures
 * are out of date, in words with an icon, so freshness is never hidden or colour-only.
 */
export function Freshness({ asOf, today }: { asOf: string | null; today: string }) {
  if (!asOf) {
    return <p className="text-sm text-fg-secondary">Not up to date yet: no checked statement.</p>;
  }
  const age = daysBetween(asOf, today);
  const stale = age > STALE_AFTER_DAYS;
  return (
    <p className="flex items-center gap-1 text-sm text-fg-secondary">
      <Clock aria-hidden="true" className="size-4" />
      <span>As of {displayDate(asOf)}</span>
      {stale ? <span className="font-medium text-warning-fg">· {age} days old, may be out of date</span> : null}
    </p>
  );
}
