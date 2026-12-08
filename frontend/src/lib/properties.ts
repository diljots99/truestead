import Decimal from "decimal.js";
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

export interface TenancyRow {
  id: string;
  unit_id: string;
  unit_name?: string;
  status: "upcoming" | "active" | "notice" | "closed";
  start_date: string;
  end_date: string | null;
  tenant: { name: string; phone: string | null; pan: string | null; id_number: string | null };
  arrears_total?: string;
}

export interface RentRow {
  id: string;
  period: string;
  due_date: string;
  amount: string;
  received: string;
  status: string;
}

export interface TicketRow {
  id: string;
  issue: string;
  status: "open" | "approved" | "in_progress" | "done" | "cancelled";
  priority: string;
  cost_bearer: string;
}

const RENT_WORDS: Record<string, string> = {
  expected: "Expected",
  received: "Received",
  partly_received: "Part received",
  overdue: "Overdue",
  waived: "Waived",
  paid_in_advance: "Paid in advance",
};

/** Rent status in words. An unknown status is shown as it came, never hidden. */
export function rentStatusWords(status: string): string {
  return RENT_WORDS[status] ?? status;
}

const TICKET_WORDS: Record<TicketRow["status"], string> = {
  open: "Open",
  approved: "Approved",
  in_progress: "In progress",
  done: "Done",
  cancelled: "Cancelled",
};

export function ticketStatusWords(status: TicketRow["status"]): string {
  return TICKET_WORDS[status];
}

const TENANCY_WORDS: Record<TenancyRow["status"], string> = {
  upcoming: "Starts soon",
  active: "Active",
  notice: "On notice",
  closed: "Moved out",
};

export function tenancyStatusWords(status: TenancyRow["status"]): string {
  return TENANCY_WORDS[status];
}

/** What is still owed on one rent month; never below zero. */
export function outstanding(row: Pick<RentRow, "amount" | "received">): string {
  const left = new Decimal(row.amount).minus(row.received);
  return (left.isNegative() ? new Decimal(0) : left).toFixed(2);
}
