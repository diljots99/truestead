import { MatchButton } from "@/components/investments/ResolveButtons";
import type { CashLegRow } from "@/lib/investments";

/** Investments whose bank line hasn't been matched yet. */
export function CashLegList({ rows }: { rows: CashLegRow[] }) {
  if (rows.length === 0) {
    return <p className="text-fg-secondary">Every investment is matched to a bank line.</p>;
  }
  return (
    <ul className="space-y-3">
      {rows.map((r) => (
        <li key={r.transaction.id} className="rounded-control border border-border p-3">
          <p className="font-medium">
            {r.transaction.type.replace(/_/g, " ")} on {r.transaction.trade_date}
          </p>
          <p className="text-sm text-fg-secondary">
            {r.auto_linkable
              ? "One bank line fits exactly; it will be linked for you."
              : r.candidates.length > 0
                ? `${r.candidates.length} bank lines could match. Pick the right one.`
                : "No bank line found yet."}
          </p>
          {r.candidates.map((c) => (
            <MatchButton
              key={`${c.entry_id}-${c.line_no}`}
              transactionId={r.transaction.id}
              entryId={c.entry_id}
              lineNo={c.line_no}
            />
          ))}
        </li>
      ))}
    </ul>
  );
}
