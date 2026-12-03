import { Money } from "@/components/Money";
import { type AllocationView, classWords } from "@/lib/investments";

interface Props {
  allocation: Pick<AllocationView, "classes" | "total" | "target">;
}

/** Allocation as a table (a text alternative to any chart): class, value, share and target. */
export function AllocationTable({ allocation }: Props) {
  if (allocation.classes.length === 0) {
    return <p className="text-fg-secondary">Nothing valued yet, so there is no allocation to show.</p>;
  }
  return (
    <table className="w-full text-left">
      <caption className="sr-only">Allocation by asset class</caption>
      <thead>
        <tr>
          <th scope="col">Asset class</th>
          <th scope="col">Value</th>
          <th scope="col">Share</th>
          <th scope="col">Your target</th>
        </tr>
      </thead>
      <tbody>
        {allocation.classes.map((c) => (
          <tr key={c.asset_class}>
            <th scope="row">{classWords(c.asset_class)}</th>
            <td>
              <Money value={c.value} />
            </td>
            <td className="tabular">{c.percent}%</td>
            <td className="tabular">
              {allocation.target[c.asset_class] ? `${allocation.target[c.asset_class]}%` : "Not set"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
