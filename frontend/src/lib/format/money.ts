import Decimal from "decimal.js";

/** Money as the API sends it: an exact decimal string plus an ISO 4217 currency (research R5). */
export interface ApiMoney {
  amount: string;
  currency: string;
}

const MINUS = "−";
const SYMBOLS: Record<string, string> = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };
const SCALE: Record<string, number> = { JPY: 0 };

/** Groups digits the Indian way: 1,23,45,678. */
export function groupIndian(integerDigits: string): string {
  if (integerDigits.length <= 3) return integerDigits;
  const last3 = integerDigits.slice(-3);
  const rest = integerDigits.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return `${rest},${last3}`;
}

export interface FormattedMoney {
  /** For display: "−₹1,23,450.00" */
  text: string;
  /** For screen readers: "minus 123450.00 rupees" */
  spoken: string;
  sign: "positive" | "negative" | "zero";
}

/**
 * Format exactly, never through floating point. `signed` shows "+" for positive amounts
 * (money in); negatives always use the true minus sign U+2212.
 */
export function formatMoney(money: ApiMoney, options: { signed?: boolean } = {}): FormattedMoney {
  const value = new Decimal(money.amount);
  const scale = SCALE[money.currency] ?? 2;
  const fixed = value.abs().toFixed(scale, Decimal.ROUND_HALF_UP);
  const [whole, fraction] = fixed.split(".");
  const grouped = groupIndian(whole);
  const symbol = SYMBOLS[money.currency] ?? `${money.currency} `;
  const body = `${symbol}${grouped}${fraction ? `.${fraction}` : ""}`;
  const sign = value.isZero() ? "zero" : value.isNegative() ? "negative" : "positive";
  const prefix = sign === "negative" ? MINUS : sign === "positive" && options.signed ? "+" : "";
  const unit = money.currency === "INR" ? "rupees" : money.currency;
  const spokenSign = sign === "negative" ? "minus " : sign === "positive" && options.signed ? "plus " : "";
  return { text: `${prefix}${body}`, spoken: `${spokenSign}${fixed} ${unit}`, sign };
}

/** Parse what a person typed ("1,23,456.78") into an exact decimal string, or null. */
export function parseAmountInput(input: string): string | null {
  const cleaned = input.replace(/[,\s₹]/g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return null;
  return new Decimal(cleaned).toFixed(2);
}
