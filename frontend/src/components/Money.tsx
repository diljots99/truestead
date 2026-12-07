import { Tooltip } from "@/components/ui/Overlays";
import { type ApiMoney, formatMoney, formatMoneyCompact } from "@/lib/format/money";

interface MoneyProps {
  value: ApiMoney | null | undefined;
  /** Show "+" for money in and colour it as an inflow (never colour alone: the sign is shown). */
  flow?: "in" | "out" | "none";
  /** Abbreviate lakhs and crores ("₹12.35 L"); the exact amount is in a tooltip and for screen readers. */
  compact?: boolean;
  /** Why the amount is unknown, shown beside the word "Unknown" ("no statement yet"). */
  reason?: string;
  className?: string;
}

/**
 * Displays money exactly: ₹, Indian grouping, two decimals, true minus sign. Unknown values show
 * the word "Unknown", never ₹0.00 (constitution Principle I), with the reason when known. Screen
 * readers hear the full amount in words ("minus 450.00 rupees"), not "dash" or an abbreviation.
 */
export function Money({ value, flow = "none", compact = false, reason, className = "" }: MoneyProps) {
  if (!value) {
    return (
      <span className={`text-money-unknown ${className}`}>
        <span className="underline decoration-dashed underline-offset-4">Unknown</span>
        {reason ? <span className="text-fg-secondary">{` (${reason})`}</span> : null}
      </span>
    );
  }
  const signed = flow === "in";
  const shown =
    flow === "out" && !value.amount.startsWith("-") ? { ...value, amount: `-${value.amount}` } : value;
  const formatted = compact ? formatMoneyCompact(shown, { signed }) : { ...formatMoney(shown, { signed }), exact: null };
  const tone = flow === "in" ? "text-money-inflow" : "text-money-outflow";
  const figure = (
    <span className={`tabular ${tone} ${className}`}>
      <span aria-hidden="true">{formatted.text}</span>
      <span className="sr-only">{formatted.spoken}</span>
    </span>
  );
  if (formatted.exact && formatted.exact !== formatted.text) {
    return (
      <Tooltip content={formatted.exact}>
        <span tabIndex={0} className="cursor-help">
          {figure}
        </span>
      </Tooltip>
    );
  }
  return figure;
}
