import { displayDate } from "@/lib/dates";
import type { WaitingPeriod } from "@/lib/insurance";

const KIND: Record<string, string> = {
  initial: "Initial wait",
  pre_existing: "Pre-existing conditions",
  specific_illness: "Specific illnesses",
  maternity: "Maternity",
  other: "Other",
};

/** Each waiting period with its end date and whether it is still running, as a list (no chart). */
export function WaitingPeriodTimeline({ periods }: { periods: WaitingPeriod[] }) {
  if (periods.length === 0) {
    return <p className="text-fg-secondary">No waiting periods recorded for this policy.</p>;
  }
  return (
    <ol className="space-y-2">
      {periods.map((p) => (
        <li key={p.id} className="rounded-control border border-line-subtle p-3 text-sm">
          <p className="font-medium">{p.label ?? KIND[p.kind] ?? p.kind}</p>
          <p>
            {p.running ? `Running until ${displayDate(p.ends_on)}` : `Ended on ${displayDate(p.ends_on)}`}
            {` (started ${displayDate(p.starts_on)})`}
          </p>
          <p className="text-fg-secondary">{p.basis}</p>
        </li>
      ))}
    </ol>
  );
}
