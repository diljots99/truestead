import { Money } from "@/components/Money";
import { RangeText } from "@/components/forecast/RangeText";
import { type Position } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";

/** Where you could be in six months. It is set apart from what you own today. */
export function PositionCard({ position }: { position: Position }) {
  return (
    <section
      aria-label="Six months ahead"
      className="space-y-3 rounded-card border border-dashed border-line-default bg-surface-sunken p-4"
    >
      <h2 className="text-sm font-medium text-fg-secondary">On {dateWords(position.on)}</h2>
      <dl className="grid gap-3 sm:grid-cols-3">
        <div>
          <dt className="text-sm text-fg-secondary">Net worth</dt>
          <dd className="font-serif text-xl font-semibold">
            <RangeText range={position.net_worth} />
          </dd>
        </div>
        <div>
          <dt className="text-sm text-fg-secondary">Money you can reach</dt>
          <dd className="font-serif text-xl font-semibold">
            <RangeText range={position.liquid_money} />
          </dd>
        </div>
        <div>
          <dt className="text-sm text-fg-secondary">Still owed on loans</dt>
          <dd className="font-serif text-xl font-semibold">
            <Money value={position.loan_outstanding} />{" "}
            <span className="text-sm text-fg-secondary">(estimate)</span>
          </dd>
        </div>
      </dl>
    </section>
  );
}
