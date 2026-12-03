import { type LotRow, holdingPeriodWords } from "@/lib/investments";

/** The lots a holding is made of, oldest first (the order a sale takes them). */
export function LotTable({ lots }: { lots: LotRow[] }) {
  if (lots.length === 0) {
    return <p className="text-fg-secondary">No units are held, so there are no lots.</p>;
  }
  return (
    <table className="w-full text-left">
      <caption className="sr-only">Lots, oldest first</caption>
      <thead>
        <tr>
          <th scope="col">Bought on</th>
          <th scope="col">Units left</th>
          <th scope="col">Cost</th>
          <th scope="col">Held for</th>
        </tr>
      </thead>
      <tbody>
        {lots.map((lot) => (
          <tr key={lot.origin_id}>
            <th scope="row">
              {lot.acquired_on}
              {lot.bonus ? <span className="ml-2 text-sm text-fg-secondary">(bonus units)</span> : null}
            </th>
            <td className="tabular">
              {lot.remaining_units} of {lot.original_units}
            </td>
            <td className="tabular">₹{lot.cost}</td>
            <td>{holdingPeriodWords(lot.holding_period_days)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
