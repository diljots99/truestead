import { AllocationTable } from "@/components/investments/AllocationTable";
import { type AllocationView, classWords } from "@/lib/investments";

const MAX_SERIES = 4;
const PATTERNS = ["solid", "diagonal", "dots", "cross"];

type Props = { allocation: Pick<AllocationView, "classes" | "total" | "target"> };

/** Share of each class as direct-labelled bars: the four biggest, the rest as "Other classes". The
 * same numbers are one click away as a table (no meaning is carried by colour alone). */
export function AllocationChart({ allocation, hideTable = false }: Props & { hideTable?: boolean }) {
  const sorted = [...allocation.classes].sort((a, b) => Number(b.percent) - Number(a.percent));
  const head = sorted.slice(0, MAX_SERIES);
  const rest = sorted.slice(MAX_SERIES);
  const other = rest.reduce((sum, c) => sum + Number(c.percent), 0);
  const bars = head.map((c) => ({ name: classWords(c.asset_class), percent: c.percent }));
  if (rest.length > 0) bars.push({ name: "Other classes", percent: other.toFixed(2) });
  return (
    <figure className="space-y-3">
      <figcaption className="font-semibold">Where your money is</figcaption>
      <ul className="space-y-2">
        {bars.map((bar, i) => (
          <li key={bar.name} className="flex items-center gap-3">
            <span className="w-36 text-sm">{bar.name}</span>
            <span
              role="img"
              aria-label={`${bar.name}, ${bar.percent} percent, ${PATTERNS[i % PATTERNS.length]} pattern`}
              data-pattern={PATTERNS[i % PATTERNS.length]}
              className="h-4 rounded-sm bg-accent"
              style={{ width: `${Math.max(Number(bar.percent), 1)}%` }}
            />
            <span className="tabular text-sm">{bar.percent}%</span>
          </li>
        ))}
      </ul>
      {hideTable ? null : (
        <details>
          <summary className="cursor-pointer text-sm">View as table</summary>
          <AllocationTable allocation={allocation} />
        </details>
      )}
    </figure>
  );
}
