import Decimal from "decimal.js";

import { Money } from "@/components/Money";
import type { StatusSplit } from "@/lib/networth";

const PARTS = [
  { key: "verified", label: "Verified", bar: "bg-fact-verified-icon" },
  { key: "derived", label: "Derived", bar: "bg-fact-derived-icon" },
  { key: "inferred", label: "Inferred", bar: "bg-fact-inferred-icon" },
  { key: "estimated", label: "Estimate", bar: "bg-fact-unknown-icon" },
] as const;

/** How much of a figure is checked against a statement and how much is not: a bar with a legend in
 * words, so the meaning never rests on colour (design-system "FactStatusBadge"). */
export function StatusMixBar({ split }: { split: StatusSplit }) {
  const amounts = PARTS.map((p) => ({ ...p, value: new Decimal(split[p.key].amount).abs() }));
  const total = amounts.reduce((sum, p) => sum.plus(p.value), new Decimal(0));
  return (
    <div className="space-y-2">
      {total.isZero() ? null : (
        <div aria-hidden="true" className="flex h-2 overflow-hidden rounded-control bg-surface-sunken">
          {amounts
            .filter((p) => !p.value.isZero())
            .map((p) => (
              <span
                key={p.key}
                data-part={p.key}
                className={p.bar}
                style={{ width: `${p.value.div(total).times(100).toFixed(2)}%` }}
              />
            ))}
        </div>
      )}
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg-secondary">
        {amounts
          .filter((p) => !p.value.isZero())
          .map((p) => (
            <li key={p.key}>
              {p.label}: <Money value={split[p.key]} />
            </li>
          ))}
        {split.unknown_count > 0 ? (
          <li>
            Unknown: {split.unknown_count} {split.unknown_count === 1 ? "item" : "items"} not counted
          </li>
        ) : null}
      </ul>
    </div>
  );
}
