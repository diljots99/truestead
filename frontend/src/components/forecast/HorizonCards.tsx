import { RangeText } from "@/components/forecast/RangeText";
import { type Horizon, horizonWords } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";

/** The household's money 30, 60, 90 days, 6 and 12 months ahead, each with its range. */
export function HorizonCards({ horizons }: { horizons: Horizon[] }) {
  if (horizons.length === 0) {
    return (
      <p className="text-sm text-fg-secondary">
        The household total is not shown because it includes accounts you cannot see.
      </p>
    );
  }
  return (
    <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
      {horizons.map((h) => (
        <li
          key={h.key}
          className="space-y-1 rounded-card border border-dashed border-line-default bg-surface-sunken p-4"
        >
          <h3 className="text-sm font-medium text-fg-secondary">{horizonWords(h.key)}</h3>
          <p className="font-serif text-xl font-semibold">
            <RangeText range={h} />
          </p>
          <p className="text-xs text-fg-secondary">{dateWords(h.date)}</p>
        </li>
      ))}
    </ul>
  );
}
