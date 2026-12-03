import { ResolveButtons } from "@/components/investments/ResolveButtons";
import type { DiscrepancyRow } from "@/lib/investments";

/** Where a statement and the platform disagree on units held. Nothing is changed for you. */
export function DiscrepancyList({ rows }: { rows: DiscrepancyRow[] }) {
  if (rows.length === 0) {
    return <p className="text-fg-secondary">No differences with your statements.</p>;
  }
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.id} className="rounded-control border border-border p-3">
          <p className="font-medium">As of {r.as_of}</p>
          <p className="text-sm">
            Statement says {r.statement_quantity} units; this platform has {r.platform_quantity}.
          </p>
          <ResolveButtons discrepancyId={r.id} />
        </li>
      ))}
    </ul>
  );
}
