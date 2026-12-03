import Link from "next/link";

import { FigureCard } from "@/components/networth/FigureCard";
import { Money } from "@/components/Money";
import { type Due, type Liquidity, dateWords } from "@/lib/networth";

const TIERS = [
  ["immediately_available", "Available now"],
  ["accessible_with_notice", "Available with notice"],
  ["locked", "Locked away"],
] as const;

function DueRow({ due }: { due: Due }) {
  return (
    <li className="flex flex-wrap justify-between gap-2">
      <span>
        {due.link ? (
          <Link className="text-fg-link underline hover:text-fg-link-hover" href={due.link}>
            {due.label}
          </Link>
        ) : (
          due.label
        )}{" "}
        <span className="text-fg-secondary">due {dateWords(due.due_date)}</span>
        {due.billed_card ? <span className="text-fg-secondary"> (billed card)</span> : null}
      </span>
      <Money value={due.amount} />
    </li>
  );
}

/** What can be spent now, what needs notice, and what is locked, then what is left after what is
 * due in the next 30 days. */
export function LiquidityView({ liquidity }: { liquidity: Liquidity }) {
  return (
    <div className="space-y-6">
      <div className="grid gap-3 md:grid-cols-3">
        {TIERS.map(([key, title]) => {
          const tier = liquidity.tiers[key];
          return (
            <FigureCard
              key={key}
              title={title}
              value={tier.amount}
              note={
                tier.unknown_count > 0
                  ? `Not counting ${tier.unknown_count} ${tier.unknown_count === 1 ? "item" : "items"} with no value yet`
                  : `${tier.item_count} ${tier.item_count === 1 ? "item" : "items"}`
              }
            />
          );
        })}
      </div>
      <section
        aria-label="After what is due"
        className="space-y-3 rounded-card border border-line-subtle bg-surface p-4"
      >
        <h2 className="font-medium">After what is due in the next {liquidity.dues_window_days} days</h2>
        <p className="font-serif text-3xl font-semibold">
          <Money value={liquidity.available_after_dues} />
        </p>
        {liquidity.dues.length === 0 && liquidity.dues_unknown.length === 0 ? (
          <p className="text-sm text-fg-secondary">Nothing is recorded as due in this time.</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {liquidity.dues.map((d) => (
              <DueRow key={d.id} due={d} />
            ))}
          </ul>
        )}
        {liquidity.dues_unknown.length > 0 ? (
          <div className="text-sm">
            <p className="text-fg-secondary">
              These are due but their amount is not known yet, so they are not taken off:
            </p>
            <ul className="space-y-1">
              {liquidity.dues_unknown.map((d) => (
                <DueRow key={d.id} due={d} />
              ))}
            </ul>
          </div>
        ) : null}
        {liquidity.unbilled_card_note ? (
          <p className="text-sm text-fg-secondary">
            Card spending not billed yet (<Money value={liquidity.unbilled_card_note} />) is not taken off
            until the bill arrives.
          </p>
        ) : null}
      </section>
    </div>
  );
}
