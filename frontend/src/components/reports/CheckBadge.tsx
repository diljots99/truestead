import { Money } from "@/components/Money";
import { type ReportCheck, cellMoney } from "@/lib/reports";

/** One reconciliation check, in words. A failed check shows what differs: it is never hidden. */
export function CheckBadge({ check }: { check: ReportCheck }) {
  if (check.ok) {
    return <li className="text-sm text-fg-secondary">Passed: {check.name.replaceAll("_", " ")}</li>;
  }
  return (
    <li className="rounded-control border border-danger-border bg-surface px-3 py-2 text-sm" role="alert">
      <strong>Doesn&apos;t add up: {check.name.replaceAll("_", " ")}.</strong> Expected{" "}
      <Money value={cellMoney(check.expected)} />, found <Money value={cellMoney(check.actual)} />, a
      difference of <Money value={cellMoney(check.difference)} />. Don&apos;t rely on this report until it is
      explained.
    </li>
  );
}
