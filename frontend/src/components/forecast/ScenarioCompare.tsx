import { FlagCard } from "@/components/forecast/FlagCard";
import { Money } from "@/components/Money";
import { RangeText } from "@/components/forecast/RangeText";
import { Alert } from "@/components/ui/Alert";
import { type Comparison, horizonWords } from "@/lib/forecast";

/** A scenario beside the base forecast. It is a what-if, never a plan of record. */
export function ScenarioCompare({ comparison }: { comparison: Comparison }) {
  return (
    <section className="space-y-4">
      <p className="text-sm font-medium text-fg-secondary">Scenario, not a plan of record</p>
      <p className="text-sm text-fg-secondary">Your base forecast has not changed.</p>
      {comparison.not_applying.length > 0 ? (
        <Alert tone="warning" title="Some changes no longer apply">
          {comparison.not_applying.length} change(s) point at something that is no longer in your forecast.
        </Alert>
      ) : null}
      <table className="w-full text-sm">
        <caption className="sr-only">Base forecast and scenario by horizon</caption>
        <thead>
          <tr className="text-left text-fg-secondary">
            <th scope="col">When</th>
            <th scope="col">Base</th>
            <th scope="col">Scenario</th>
            <th scope="col">Difference</th>
          </tr>
        </thead>
        <tbody>
          {comparison.horizons.map((h) => (
            <tr key={h.key}>
              <th scope="row" className="font-normal">
                {horizonWords(h.key)}
              </th>
              <td>
                <RangeText range={h.base} />
              </td>
              <td>
                <RangeText range={h.scenario} />
              </td>
              <td>
                <Money value={h.difference} flow="none" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {comparison.new_flags.length > 0 ? (
        <div className="space-y-2">
          <h3 className="font-medium">New shortfalls this would cause</h3>
          {comparison.new_flags.map((f) => (
            <FlagCard key={`${f.account_id}-${f.first_breach_date}`} flag={f} />
          ))}
        </div>
      ) : null}
      {comparison.cleared_flags.length > 0 ? (
        <p className="text-sm">It would clear {comparison.cleared_flags.length} shortfall(s) you have now.</p>
      ) : null}
    </section>
  );
}
