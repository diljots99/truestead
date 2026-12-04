import { Alert } from "@/components/ui/Alert";
import { Money } from "@/components/Money";
import { type LateEffect, horizonWords } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";

/** Income that was expected and has not arrived. It is shown as expected, not as received. */
export function LateIncomeNotice({ effects }: { effects: LateEffect[] }) {
  if (effects.length === 0) return null;
  return (
    <div className="space-y-3">
      {effects.map((e) => (
        <Alert key={e.income_name} tone="info" title={`${e.income_name} is expected, not yet received`}>
          <p>If it arrives on {dateWords(e.assumed_arrival)} instead:</p>
          <ul className="list-disc pl-5">
            {e.balance_difference_by_horizon.map((h) => (
              <li key={h.key}>
                {horizonWords(h.key)}: <Money value={h.difference} flow="none" /> compared with now
              </li>
            ))}
          </ul>
          {e.new_flags.length > 0 ? (
            <p>That would also start {e.new_flags.length} new shortfall(s).</p>
          ) : null}
        </Alert>
      ))}
    </div>
  );
}
