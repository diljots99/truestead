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

const LAKH = new Decimal("100000");
const CRORE = new Decimal("10000000");

/**
 * Short form for tight spaces: "₹12.35 L" (lakh) or "₹1.23 Cr" (crore) for INR amounts of a lakh or
 * more. Anything smaller, or in another currency, keeps the exact text. `exact` is always the full
 * figure, for a tooltip, so the abbreviation never hides the real amount.
 */
export function formatMoneyCompact(money: ApiMoney, options: { signed?: boolean } = {}): FormattedMoney & { exact: string } {
  const full = formatMoney(money, options);
  const value = new Decimal(money.amount);
  const abs = value.abs();
  if (money.currency !== "INR" || abs.lessThan(LAKH)) return { ...full, exact: full.text };
  const crore = abs.greaterThanOrEqualTo(CRORE);
  const short = abs.div(crore ? CRORE : LAKH).toFixed(2, Decimal.ROUND_HALF_UP);
  const prefix = value.isNegative() ? MINUS : options.signed ? "+" : "";
  return { ...full, text: `${prefix}₹${short} ${crore ? "Cr" : "L"}`, exact: full.text };
}

/** Parse what a person typed ("1,23,456.78") into an exact decimal string, or null. */
export function parseAmountInput(input: string): string | null {
  const cleaned = input.replace(/[,\s₹]/g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return null;
  return new Decimal(cleaned).toFixed(2);
}

/**
 * How much of `total` is not yet placed in a part, as an exact decimal string ("200.00", or
 * "-10.00" when the parts are over). Blank or unreadable parts count as nothing. This only guides
 * the form: the server refuses an unbalanced split and its answer is final.
 */
export function unplaced(total: string, parts: string[]): string {
  const placed = parts.reduce((sum, text) => sum.plus(parseAmountInput(text) ?? "0"), new Decimal(0));
  return new Decimal(total).minus(placed).toFixed(2);
}

export interface JournalRow {
  debit: string;
  credit: string;
}

/**
 * Debits minus credits across typed journal rows, as an exact decimal string ("0.00" when they
 * match). Blank or unreadable cells count as nothing. The server makes the final check.
 */
export function journalDifference(rows: JournalRow[]): string {
  const sum = (cells: string[]) =>
    cells.reduce((acc, text) => acc.plus(parseAmountInput(text) ?? "0"), new Decimal(0));
  return sum(rows.map((r) => r.debit))
    .minus(sum(rows.map((r) => r.credit)))
    .toFixed(2);
}
