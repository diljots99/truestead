import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/insurance/StatusBadge";
import { displayDate } from "@/lib/dates";
import { type ClaimRow, inr } from "@/lib/insurance";

const EVENT: Record<string, string> = {
  filed: "Filed",
  queried: "Insurer asked a question",
  approved: "Approved",
  settled: "Settled",
  rejected: "Rejected",
  closed: "Closed",
};

/** Claims with their steps in order, what was claimed, paid and left to you. */
export function ClaimTimeline({ claims }: { claims: ClaimRow[] }) {
  if (claims.length === 0) {
    return <p className="text-fg-secondary">No claims recorded.</p>;
  }
  return (
    <ul className="space-y-4">
      {claims.map((c) => (
        <li key={c.id} className="rounded-card border border-line-subtle bg-surface p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-medium">
              {displayDate(c.event_date)}
              {c.provider_name ? `, ${c.provider_name}` : ""}
            </p>
            <StatusBadge status={c.status} label={EVENT[c.status] ?? c.status} />
          </div>
          <p className="text-sm">
            Claimed <Money value={inr(c.claimed_amount)} />
            {c.settled_amount ? (
              <>
                , paid <Money value={inr(c.settled_amount)} />, left to you{" "}
                <Money value={inr(c.out_of_pocket)} />
              </>
            ) : null}
          </p>
          <ol className="mt-2 space-y-1 text-sm">
            {c.events.map((e) => (
              <li key={e.id}>
                {displayDate(e.occurred_on)}: {EVENT[e.kind] ?? e.kind}
                {e.deduction_reason ? ` (${e.deduction_reason})` : ""}
              </li>
            ))}
          </ol>
        </li>
      ))}
    </ul>
  );
}
