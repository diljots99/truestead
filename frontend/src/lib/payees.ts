import { type ApiMoney, formatMoney } from "@/lib/format/money";

/** Types and words for UPI ids and the people you pay (spec 024). */
export interface UpiRef {
  id: string;
  value: string;
}

export type BalanceDirection = "they_owe_you" | "you_owe_them" | "settled" | "unknown";

export interface Balance {
  amount: string | null;
  currency: string | null;
  direction: BalanceDirection;
}

export interface PayeeRow {
  id: string;
  name: string;
  notes: string;
  roles: string[];
  upi_ids: UpiRef[];
  name_variants: string[];
  entry_count: number | null;
  last_seen: string | null;
  balance: Balance | null;
}

export interface PayeePage {
  count: number;
  page: number;
  page_size: number;
  results: PayeeRow[];
}

export interface Association {
  id: string;
  entry_id: string;
  payee_id: string;
  payee_name: string;
  kind: string;
  amount: string | null;
  note: string;
  moves_balance: boolean;
}

export interface PayeeEntry {
  entry_id: string;
  date: string;
  narration: string;
  amount: string;
  currency: string;
  direction: "out" | "in" | null;
  associations: Association[];
}

export interface BalanceRowView {
  association_id: string;
  entry_id: string;
  date: string;
  kind: string;
  amount: string;
  narration: string;
  running: string | null;
}

export interface BalanceDetail {
  currency: string | null;
  balance: string | null;
  direction: BalanceDirection;
  rows: BalanceRowView[];
}

export const ROLE_SUGGESTIONS = ["family", "friend", "rent", "household help", "business", "lender", "borrower"];

export const KIND_WORDS: Record<string, string> = {
  lent: "Money I lent",
  repaid_to_me: "Repaid to me",
  borrowed: "Money I borrowed",
  repaid_by_me: "Repaid by me",
  shared_cost: "Shared cost",
  gift: "Gift",
  rent: "Rent",
  household_help: "Household help",
  business: "Business",
  other: "Other",
};

export const PAGE_SIZE = 25;

/** "family, House help" to ["family", "house help"]: the server tidies the rest. */
export function parseRoles(text: string): string[] {
  return text
    .split(",")
    .map((r) => r.trim())
    .filter(Boolean);
}

/** The balance in plain words, never a bare sign. Unknown says why. */
export function balanceWords(balance: Balance | null | undefined): string {
  if (!balance) return "Nothing recorded";
  if (balance.direction === "unknown" || balance.amount === null || balance.currency === null) {
    return "Unknown (the payments are in more than one currency)";
  }
  if (balance.direction === "settled") return "Settled";
  const money = asMoney(balance);
  return balance.direction === "they_owe_you" ? `Owes you ${money}` : `You owe ${money}`;
}

function asMoney(balance: Balance): string {
  const amount = balance.amount!.replace("-", "");
  return formatMoney({ amount, currency: balance.currency! }).text;
}

export function moneyOf(amount: string, currency: string): ApiMoney {
  return { amount, currency };
}

export function listQuery(o: {
  page: number;
  search: string;
  role: string;
  ordering: string;
}): string {
  const q = new URLSearchParams({ page: String(o.page), page_size: String(PAGE_SIZE), ordering: o.ordering });
  if (o.search.trim()) q.set("search", o.search.trim());
  if (o.role) q.set("role", o.role);
  return `/payees?${q.toString()}`;
}

/** The DataTable sort key and direction to the API's ordering word, and back. */
export function toOrdering(key: string, direction: "ascending" | "descending"): string {
  const word = key === "entries" ? "entries" : key === "last_seen" ? "last_seen" : "name";
  return direction === "descending" ? `-${word}` : word;
}

export function fromOrdering(ordering: string): { key: string; direction: "ascending" | "descending" } {
  const descending = ordering.startsWith("-");
  return { key: descending ? ordering.slice(1) : ordering, direction: descending ? "descending" : "ascending" };
}
