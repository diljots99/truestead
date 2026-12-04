import { type AllocationView, classWords } from "@/lib/investments";

/** How far each class is from your target, in points. Information only: it never says what to do. */
export function DriftTable({ drift }: { drift: AllocationView["drift"] }) {
  const rows = drift.filter((d) => d.target_percent !== undefined);
  if (rows.length === 0) return <p className="text-fg-secondary">Set a target to see how far you are from it.</p>;
  return (
    <table className="w-full text-left">
      <caption className="sr-only">Distance from your target</caption>
      <thead>
        <tr>
          <th scope="col">Asset class</th>
          <th scope="col">Now</th>
          <th scope="col">Target</th>
          <th scope="col">Difference</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((d) => {
          const diff = Number(d.actual_percent) - Number(d.target_percent);
          const words = diff === 0 ? "On target" : `${diff > 0 ? "Over" : "Under"} by ${Math.abs(diff).toFixed(2)} points`;
          return (
            <tr key={d.asset_class}>
              <th scope="row">{classWords(d.asset_class)}</th>
              <td className="tabular">{d.actual_percent}%</td>
              <td className="tabular">{d.target_percent}%</td>
              <td>{words}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
