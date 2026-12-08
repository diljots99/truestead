import Decimal from "decimal.js";

import type { components } from "@/lib/api/schema";
import type { ApiMoney } from "@/lib/format/money";

type Entry = components["schemas"]["Entry"];

/** One entry as it touches a single account: the money that went to its debit or credit side. */
export interface AccountRow {
  id: string;
  date: string | null;
  description: string;
  category: string | null;
  /** Debit side of this account: money in for a bank account, a payment for a card. */
  debit: ApiMoney | null;
  /** Credit side of this account: money out for a bank account, a purchase for a card. */
  credit: ApiMoney | null;
  /** Plain words for whether the entry is checked. */
  marker: string;
}

/** Column wording: a card is money you owe, so its columns say paid off and spent. */
export function columnWords(nature: string | null | undefined) {
  return nature === "owed" || nature === "owed_to_me"
    ? { debit: "Paid off", credit: "Spent", noun: "Money you owe" }
    : { debit: "Money in", credit: "Money out", noun: "Your money" };
}

function categoryOf(entry: Entry, ledgerAccountId: string): string | null {
  const names = new Set<string>();
  for (const line of entry.lines ?? []) {
    if (line.account_id !== ledgerAccountId && line.category?.name) names.add(line.category.name);
  }
  if (names.size > 1) return "Split";
  if (names.size === 1) return [...names][0];
  return entry.kind === "transfer" ? "Transfer" : null;
}

function markerOf(entry: Entry): string {
  if (entry.state === "draft") return "Draft";
  return entry.status === "Verified" ? "Verified" : "Not verified yet";
}

/** Net the entry's lines on this account (an entry can touch it twice) into one in or out figure. */
export function toAccountRow(entry: Entry, ledgerAccountId: string): AccountRow {
  let net = new Decimal(0);
  let currency = "INR";
  for (const line of entry.lines ?? []) {
    if (line.account_id !== ledgerAccountId) continue;
    currency = line.amount?.currency ?? currency;
    const amount = new Decimal(line.amount?.amount ?? 0);
    net = line.side === "D" ? net.plus(amount) : net.minus(amount);
  }
  return {
    id: entry.id ?? "",
    date: entry.date ?? null,
    description: entry.description || "No description",
    category: categoryOf(entry, ledgerAccountId),
    debit: net.gt(0) ? { amount: net.toFixed(2), currency } : null,
    credit: net.lt(0) ? { amount: net.abs().toFixed(2), currency } : null,
    marker: markerOf(entry),
  };
}
