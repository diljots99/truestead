import { FactBadge } from "@/components/goals/FactBadge";
import { Money } from "@/components/Money";
import { type SourceRow, dateWords, unknownWords } from "@/lib/goals";

/** The money behind a goal: each source's counted amount, or Unknown with the reason. */
export function SourceTable({ sources }: { sources: SourceRow[] }) {
  if (sources.length === 0) {
    return <p className="text-sm text-fg-secondary">No money is linked to this goal yet.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Money counted towards this goal</caption>
        <thead>
          <tr className="border-b border-line-subtle">
            <th scope="col" className="py-2 pr-4 font-medium">Source</th>
            <th scope="col" className="py-2 pr-4 font-medium">Counted</th>
            <th scope="col" className="py-2 pr-4 font-medium">Balance</th>
            <th scope="col" className="py-2 font-medium">Status</th>
          </tr>
        </thead>
        <tbody>
          {sources.map((s) => (
            <tr key={`${s.source_type}-${s.earmark_id ?? s.source_id}`} className="border-b border-line-subtle align-top">
              <th scope="row" className="py-2 pr-4 font-normal">
                {s.name}
                {s.last4 ? <span className="text-fg-secondary"> ····{s.last4}</span> : null}
                <span className="block text-fg-secondary">
                  {s.earmark_id ? "Part of an account (earmarked)" : "Whole account or holding"}
                </span>
              </th>
              <td className="py-2 pr-4">
                <Money value={s.counted} />
                {s.counted === null ? <span className="block text-fg-secondary">{unknownWords(s.unknown_reason)}</span> : null}
                {s.shortfall && s.shortfall.amount !== "0.00" ? (
                  <span className="block text-fg-secondary">
                    Short by <Money value={s.shortfall} /> because the account holds less than is earmarked.
                  </span>
                ) : null}
              </td>
              <td className="py-2 pr-4">
                <Money value={s.balance} />
                {s.as_of ? <span className="block text-fg-secondary">as of {dateWords(s.as_of)}</span> : null}
              </td>
              <td className="py-2">
                <FactBadge status={s.value_status} />
                {s.ineligible ? (
                  <span className="block text-fg-secondary">No longer eligible, so it isn&apos;t counted.</span>
                ) : null}
                {s.held_in_other_name ? <span className="block text-fg-secondary">Held in another name.</span> : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
