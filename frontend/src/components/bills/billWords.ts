import Decimal from "decimal.js";

import { displayDate } from "@/lib/dates";
import { formatMoney } from "@/lib/format/money";

export const inr = (value: Decimal | string) =>
  formatMoney({ amount: new Decimal(value).toFixed(2), currency: "INR" }).text;

export function periodWords(start: string | null | undefined, end: string | null | undefined): string {
  if (start && end) return `${displayDate(start)} to ${displayDate(end)}`;
  return "Not known";
}

export function plusDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}
