import { type ApiMoney, formatMoney } from "@/lib/format/money";

interface MoneyProps {
  value: ApiMoney | null | undefined;
  /** Show "+" for money in and colour it as an inflow (never colour alone: the sign is shown). */
  flow?: "in" | "out" | "none";
  className?: string;
}

/**
 * Displays money exactly: ₹, Indian grouping, two decimals, true minus sign. Unknown values show
 * the word "Unknown", never ₹0.00 (constitution Principle I). Screen readers hear the amount in
 * words ("minus 450.00 rupees"), not "dash".
 */
export function Money({ value, flow = "none", className = "" }: MoneyProps) {
  if (!value) {
    return (
      <span className={`text-money-unknown underline decoration-dashed underline-offset-4 ${className}`}>
        Unknown
      </span>
    );
  }
  const signed = flow === "in";
  const shown =
    flow === "out" && !value.amount.startsWith("-") ? { ...value, amount: `-${value.amount}` } : value;
  const formatted = formatMoney(shown, { signed });
  const tone = flow === "in" ? "text-money-inflow" : "text-money-outflow";
  return (
    <span className={`tabular ${tone} ${className}`}>
      <span aria-hidden="true">{formatted.text}</span>
      <span className="sr-only">{formatted.spoken}</span>
    </span>
  );
}
