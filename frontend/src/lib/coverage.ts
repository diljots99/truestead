const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-04" as "Apr 2026". */
export function monthLabel(month: string): string {
  return `${MONTHS[Number(month.slice(5, 7)) - 1]} ${month.slice(0, 4)}`;
}

/** What each coverage state means, in the words the owner sees (never colour alone). */
export const COVERAGE_LABEL: Record<string, string> = {
  reconciled: "Reconciled",
  received_not_reconciled: "Received, not reconciled",
  broken: "Reconciliation broken",
  missing: "Missing",
  partial: "Partly covered",
  not_yet_due: "Not due yet",
  not_applicable: "Not applicable",
};
