import { CircleHelp, Clock } from "lucide-react";

import { Money } from "@/components/Money";
import { type HoldingView, sourceWords } from "@/lib/investments";

interface Props {
  holding: Pick<
    HoldingView,
    "display_name" | "value" | "unvalued" | "stale" | "value_source" | "value_date" | "value_note"
  >;
}

/**
 * A holding's value with where it came from. No value is "Unknown" (never ₹0.00), and an old one
 * says so in words as well as an icon (Principles I and XII).
 */
export function HoldingValueCell({ holding }: Props) {
  if (holding.unvalued || !holding.value) {
    return (
      <span className="inline-flex flex-col">
        <span className="inline-flex items-center gap-1 text-money-unknown">
          <CircleHelp aria-hidden="true" className="size-4" />
          Unknown
        </span>
        {holding.value_note ? <span className="text-sm text-fg-secondary">{holding.value_note}</span> : null}
      </span>
    );
  }
  return (
    <span className="inline-flex flex-col">
      <Money value={holding.value} />
      <span className="text-sm text-fg-secondary">
        {sourceWords(holding.value_source)}
        {holding.value_date ? `, ${holding.value_date}` : ""}
      </span>
      {holding.stale ? (
        <span className="inline-flex items-center gap-1 text-sm text-warning-fg">
          <Clock aria-hidden="true" className="size-4" />
          This price is more than 5 working days old.
        </span>
      ) : null}
    </span>
  );
}
