import { Money } from "@/components/Money";
import { type ContributionAverage, type ContributionMonth, monthWords } from "@/lib/goals";

/** Net money in per month, with growth beside it; months that couldn't be read say Unknown. */
export function ContributionTable({
  months,
  average,
  ownRowsOnly,
}: {
  months: ContributionMonth[];
  average: ContributionAverage;
  ownRowsOnly: boolean;
}) {
  if (months.length === 0) {
    return <p className="text-sm text-fg-secondary">No full month has passed since money was linked.</p>;
  }
  return (
    <div className="space-y-2">
      {ownRowsOnly ? <p className="text-sm text-fg-secondary">Only your own contributions are shown.</p> : null}
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Contributions by month</caption>
        <thead>
          <tr className="border-b border-line-subtle">
            <th scope="col" className="py-2 pr-4 font-medium">Month</th>
            <th scope="col" className="py-2 pr-4 font-medium">{ownRowsOnly ? "Your money added" : "Money added"}</th>
            {ownRowsOnly ? null : <th scope="col" className="py-2 font-medium">Growth</th>}
          </tr>
        </thead>
        <tbody>
          {months.map((m) => (
            <tr key={m.month} className="border-b border-line-subtle">
              <th scope="row" className="py-2 pr-4 font-normal">{monthWords(m.month)}</th>
              <td className="py-2 pr-4">
                <Money
                  value={ownRowsOnly ? (m.by_member[0]?.net_contribution ?? null) : m.unknown ? null : (m.net_contribution ?? null)}
                  flow="in"
                />
              </td>
              {ownRowsOnly ? null : (
                <td className="py-2"><Money value={m.unknown ? null : (m.growth ?? null)} flow="in" /></td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-sm text-fg-secondary">
        Average over {average.months_used} months: <Money value={average.amount} flow="in" />
      </p>
    </div>
  );
}
