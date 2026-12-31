import Decimal from "decimal.js";
import { formatMoney, type ApiMoney } from "@/lib/format/money";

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

/* ---- Property record details (025) ---- */

export interface PropertyDetails {
  property_type: string;
  city: string | null;
  locality: string | null;
  pin_code: string | null;
  area_sqft: string | null;
  address_set: boolean;
  registry_ref_set: boolean;
  property_tax_ref_last4: string | null;
  possession_person_ids: string[];
}

export interface MeterRow {
  id: string;
  kind: string;
  utility: string;
  unit_id: string | null;
  identifier: string | null;
  active: boolean;
  provider: string | null;
  office: string | null;
  name_on_bill: string | null;
  tariff_category: string | null;
  sanctioned_load_kw: string | null;
  connected_on: string | null;
  meter_number: string | null;
  previous_identifier: string | null;
  note: string;
}

export interface RunningCostRow {
  id: string;
  kind: "society" | "internet" | "other";
  provider: string;
  reference: string | null;
  monthly_amount: string | null;
  payer: "owner" | "tenant" | "unknown";
  active: boolean;
  note: string;
}

const PROPERTY_TYPE_WORDS: Record<string, string> = {
  flat: "Flat",
  house: "House",
  plot: "Plot",
  commercial: "Shop or commercial",
  agricultural: "Agricultural land",
  other: "Other",
};

export function propertyTypeWords(type: string): string {
  return PROPERTY_TYPE_WORDS[type] ?? type;
}

const COST_WORDS: Record<RunningCostRow["kind"], string> = {
  society: "Society maintenance",
  internet: "Internet",
  other: "Other running cost",
};

export function costKindWords(kind: RunningCostRow["kind"]): string {
  return COST_WORDS[kind];
}

const PAYER_WORDS: Record<RunningCostRow["payer"], string> = {
  owner: "You pay",
  tenant: "The tenant pays",
  unknown: "Who pays: not known yet",
};

export function payerWords(payer: RunningCostRow["payer"]): string {
  return PAYER_WORDS[payer];
}

/** A monthly amount, or "Not known yet": an unknown amount is never shown as zero. */
export function monthlyWords(amount: string | null): string {
  return amount === null ? "Amount not known yet" : `${formatMoney(inr(amount)).text} a month`;
}

/** The place line: locality, city and pin code, whichever are recorded. */
export function placeWords(d: Pick<PropertyDetails, "locality" | "city" | "pin_code">): string {
  const parts = [d.locality, d.city, d.pin_code].filter((p): p is string => Boolean(p));
  return parts.length > 0 ? parts.join(", ") : "Not recorded";
}

export interface TenantBill {
  id: string;
  number: string | null;
  status: string;
  period: string;
  total: string;
  lines: { kind: string; amount: string; description: string; computation?: unknown }[];
}
export interface RentReceipt {
  document_id: string;
  number: string;
  from: string;
  to: string;
  amount: string;
}
