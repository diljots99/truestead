import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { Popover } from "@/components/ui/Overlays";
import { displayDate } from "@/lib/dates";

export interface FactStatusChange {
  status: string;
  /** YYYY-MM-DD */
  on: string;
  note?: string;
}

/**
 * The fact-status badge with its history one click away. With no history it is the plain badge;
 * with history the badge becomes a button that opens a dated list of how the fact got here.
 */
export function FactStatusHistory({
  status,
  history = [],
}: {
  status: string | null | undefined;
  history?: FactStatusChange[];
}) {
  if (history.length === 0) return <FactStatusBadge status={status} />;
  return (
    <Popover
      label="Status history"
      trigger={
        <button type="button" className="rounded-badge" aria-label={`${status ?? "Draft"}: show status history`}>
          <FactStatusBadge status={status} />
        </button>
      }
    >
      <h3 className="mb-2 font-medium">Status history</h3>
      <ol className="grid gap-2">
        {history.map((change) => (
          <li key={`${change.on}-${change.status}`}>
            <span className="font-medium">{change.status}</span> · {displayDate(change.on)}
            {change.note ? <span className="block text-fg-secondary">{change.note}</span> : null}
          </li>
        ))}
      </ol>
    </Popover>
  );
}
