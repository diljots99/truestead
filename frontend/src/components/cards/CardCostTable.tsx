import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { CHARGE_TYPE_WORDS, type CostReport } from "@/lib/cards";

/** What each card costs in a period, by kind of charge; every row is the sum of its lines. */
export function CardCostTable({ report }: { report: CostReport }) {
  const rows = report.types;
  return (
    <section aria-labelledby={`cost-${report.nickname}`} className="space-y-3">
      <h2 id={`cost-${report.nickname}`} className="text-lg font-semibold">
        {report.nickname}
      </h2>
      {report.needs_type.length > 0 ? (
        <Alert tone="info" title={`${report.needs_type.length} charge(s) need a type`}>
          We guessed these from their wording. Check them so the totals stay right.
        </Alert>
      ) : null}
      {rows.length === 0 ? (
        <p className="text-sm text-fg-secondary">No fees, interest or rewards in this period.</p>
      ) : (
        <table className="w-full text-sm">
          <caption className="sr-only">Costs and benefits of {report.nickname}</caption>
          <thead>
            <tr className="text-left text-fg-secondary">
              <th scope="col">Kind</th>
              <th scope="col">Cost or benefit</th>
              <th scope="col" className="text-right">
                Amount
              </th>
              <th scope="col" className="text-right">
                Lines
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.charge_type}>
                <th scope="row" className="text-left font-normal">
                  {CHARGE_TYPE_WORDS[row.charge_type] ?? row.charge_type}
                </th>
                <td>{row.kind === "benefit" ? "Benefit" : "Cost"}</td>
                <td className="text-right">
                  <Money value={row.total} />
                </td>
                <td className="text-right tabular">{row.entry_ids.length}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" className="text-left" colSpan={2}>
                Net cost of the card
              </th>
              <td className="text-right font-semibold">
                <Money value={report.net_cost} />
              </td>
              <td />
            </tr>
          </tfoot>
        </table>
      )}
    </section>
  );
}
