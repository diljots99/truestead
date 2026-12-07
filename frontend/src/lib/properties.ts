import type { ApiMoney } from "@/lib/format/money";

/** Shapes and wording for property management (F22). Amounts arrive as exact decimal strings. */

export interface ManagedProperty {
  id: string;
  asset_id: string;
  name: string;
  use: "self_occupied" | "let_out" | "partly_let" | "vacant";
  person_in_charge_id: string;
  occupancy?: Record<string, "occupied" | "vacant" | "notice">;
}

export interface UnitRow {
  id: string;
  name: string;
  type: string;
  asking_rent: string | null;
  status: string;
}

export interface PnlResponse {
  label: string;
  period: { from: string; to: string };
  rental_income: string;
  expenses: Record<string, string>;
  noi: string;
  loan_interest: string;
  after_interest: string;
  gross_yield: string | null;
  net_yield: string | null;
  vacancy_loss: string | null;
  unknown: { yield: boolean; vacancy_loss: boolean };
  valuation: { source: string | null; as_of: string | null };
}

export const BUCKETS = ["0-30", "31-60", "61-90", "over-90"] as const;
export type Bucket = (typeof BUCKETS)[number];

const USE_WORDS: Record<ManagedProperty["use"], string> = {
  self_occupied: "You live here",
  let_out: "Let out",
  partly_let: "Partly let",
  vacant: "Empty",
};

export function usageWords(use: ManagedProperty["use"]): string {
  return USE_WORDS[use];
}

const BUCKET_WORDS: Record<Bucket, string> = {
  "0-30": "Up to 30 days late",
  "31-60": "31 to 60 days late",
  "61-90": "61 to 90 days late",
  "over-90": "More than 90 days late",
};

export function bucketWords(bucket: Bucket): string {
  return BUCKET_WORDS[bucket];
}

export function inr(amount: string): ApiMoney {
  return { amount, currency: "INR" };
}

/** A yield is shown with its percent sign, or as Unknown with the reason: never as zero. */
export function yieldWords(value: string | null): string {
  return value === null ? "Unknown: add the property's value to see this" : `${value}%`;
}

/** How many units are occupied, for the list: "2 of 3 let". */
export function occupancyWords(occupancy: ManagedProperty["occupancy"]): string {
  const states = Object.values(occupancy ?? {});
  if (states.length === 0) return "No units yet";
  const let_ = states.filter((s) => s !== "vacant").length;
  return `${let_} of ${states.length} let`;
}
