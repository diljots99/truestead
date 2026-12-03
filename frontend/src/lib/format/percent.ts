import Decimal from "decimal.js";

/** Parse a typed percentage ("50", "33.333334") into a normalised string, or null if it is not one. */
export function parsePercent(input: string): string | null {
  const cleaned = input.trim().replace(/%$/, "").trim();
  if (!/^\d{1,3}(\.\d{1,6})?$/.test(cleaned)) return null;
  const value = new Decimal(cleaned);
  return value.lte(100) ? value.toString() : null;
}

/** Sum of the typed percentages; cells that are blank or not a percentage count as nothing. */
export function percentTotal(values: string[]): string {
  return values.reduce((sum, text) => sum.plus(parsePercent(text) ?? "0"), new Decimal(0)).toString();
}

export interface PercentCheck {
  ok: boolean;
  total: string;
  /** Plain words: "adds up to 100%" or "adds up to 90%: add 10%". */
  text: string;
}

/** Whether a column of percentages adds up to exactly 100, in words. */
export function checkPercentTotal(values: string[]): PercentCheck {
  const total = percentTotal(values);
  const gap = new Decimal(100).minus(total);
  if (gap.isZero()) return { ok: true, total, text: "adds up to 100%" };
  return {
    ok: false,
    total,
    text: gap.gt(0)
      ? `adds up to ${total}%: add ${gap.toString()}%`
      : `adds up to ${total}%: take off ${gap.abs().toString()}%`,
  };
}
