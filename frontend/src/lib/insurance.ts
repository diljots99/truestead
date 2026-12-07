import type { ApiMoney } from "@/lib/format/money";

/** What the insurance API sends (typed here, like the other feature pages, until the schema is regenerated). */
export interface PolicyCard {
  id: string;
  policy_type: string;
  insurer_name: string;
  plan_name: string | null;
  number_last4: string | null;
  term_start_date: string | null;
  term_end_date: string | null;
  renewal_date: string | null;
  sum_assured: string | null;
  sum_assured_status: "Known" | "Unknown";
  status: string;
  status_label: string;
  voided: boolean;
  insured: { person_id: string; name: string | null; role: string }[];
}

export interface WaitingPeriod {
  id: string;
  kind: string;
  label: string | null;
  person_id: string | null;
  starts_on: string;
  ends_on: string;
  running: boolean;
  basis: string;
}

export interface PolicyDetail extends PolicyCard {
  waiting_periods?: WaitingPeriod[];
  nominee_note?: string | null;
}

export interface DueRow {
  id: string;
  period_label: string | null;
  due_date: string;
  amount: string;
  paid_amount: string;
  grace_end_date: string | null;
  status: string;
}

export interface Proposal {
  entry_id: string;
  entry_date: string;
  description: string;
  amount: string;
  reason: string;
}

export interface ClaimRow {
  id: string;
  policy_id: string;
  event_date: string;
  claim_kind: string;
  provider_name: string | null;
  claimed_amount: string;
  status: string;
  settled_amount: string | null;
  out_of_pocket: string | null;
  events: {
    id: string;
    kind: string;
    occurred_on: string;
    amount: string | null;
    deduction_reason: string | null;
  }[];
}

export interface CoverLine {
  policy_id: string;
  label: string;
  kind: string;
  sum_assured: string | null;
  sum_assured_status: "Known" | "Unknown";
  note: string | null;
}

export interface CoverageData {
  as_of: string;
  people: {
    person_id: string;
    name: string;
    life: CoverLine[];
    health: CoverLine[];
    personal_accident: CoverLine[];
    critical_illness: CoverLine[];
    no_health_cover: boolean;
    no_health_cover_text: string | null;
  }[];
  assets: {
    label: string;
    insured: boolean;
    until: string | null;
    uninsured_since: string | null;
    note: string | null;
  }[];
  targets: {
    id: string;
    cover_type: string;
    label: string;
    target_amount: string | null;
    target_status: "Known" | "Unknown";
    missing_inputs: string[];
    cover: string | null;
    difference: string | null;
  }[];
  excluded_note: string | null;
}

export interface GrantRow {
  id: string;
  grantee_person_id: string;
  expires_at: string | null;
  status: "active" | "expired" | "revoked";
  areas: { policy_id: string; area: string; access: string }[];
}

const TYPE_LABELS: Record<string, string> = {
  term_life: "Term life",
  endowment: "Endowment",
  money_back: "Money back",
  ulip: "Unit-linked plan",
  health_individual: "Health (individual)",
  health_floater: "Health (family floater)",
  health_top_up: "Health top-up",
  health_super_top_up: "Health super top-up",
  group_health: "Group health",
  group_life: "Group life",
  personal_accident: "Personal accident",
  critical_illness: "Critical illness",
  motor: "Motor",
  home: "Home",
  travel: "Travel",
  other: "Other",
};

/** A policy type in plain words; unknown codes fall back to the code with spaces. */
export function policyTypeLabel(type: string): string {
  return TYPE_LABELS[type] ?? type.replace(/_/g, " ");
}

export const POLICY_TYPE_OPTIONS: [string, string][] = Object.entries(TYPE_LABELS);

/** A money string from the API as the shared money shape; null stays null so it shows "Unknown". */
export function inr(value: string | null | undefined): ApiMoney | null {
  return value ? { amount: value, currency: "INR" } : null;
}

const GOOD = new Set(["active", "paid", "settled", "closed"]);
const BAD = new Set(["lapsed", "may_have_lapsed", "rejected", "expired"]);

/** Which tone a status uses; the word is always shown next to it. */
export function statusTone(status: string): "success" | "warning" | "danger" | "info" {
  if (GOOD.has(status)) return "success";
  if (BAD.has(status)) return "danger";
  if (status === "in_grace" || status === "overdue") return "warning";
  return "info";
}

const AREA_LABELS: Record<string, string> = {
  details: "Details",
  premiums: "Premiums",
  claims: "Claims",
  documents: "Documents",
  nominees: "Nominees",
};

export function areaLabel(area: string): string {
  return AREA_LABELS[area] ?? area;
}
