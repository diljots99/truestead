import type { ApiMoney } from "@/lib/format/money";

/** The tax planner's shapes (specs/016-tax-planner/contracts/openapi.yaml). Every figure is an
 * estimate; the label always travels with it. */
export interface RuleSetRef {
  id: string;
  assessment_year: string;
  version: number;
  content_hash: string;
  approval_state: string;
}

export interface TaxLine {
  id: string;
  label: string;
  section: string;
  section_name: string;
  amount: ApiMoney;
  actual_to_date: ApiMoney | null;
  projected: ApiMoney | null;
  status: string;
  provisional: boolean;
  available: boolean;
  source_count: number;
}

export interface Head {
  head: string;
  total: ApiMoney;
  lines: TaxLine[];
}

export interface Computation {
  regime: "old" | "new";
  heads: Head[];
  gross_total_income: ApiMoney;
  deductions: TaxLine[];
  taxable_income: ApiMoney;
  rebate: ApiMoney;
  surcharge: ApiMoney;
  cess: ApiMoney;
  total_tax: ApiMoney;
}

export interface Notice {
  kind: string;
  message: string;
}

export interface Estimate {
  assessment_year: string;
  financial_year: number;
  label: string;
  rule_set: RuleSetRef;
  basis_date: string;
  provisional_reasons: string[];
  needs_confirmation: Notice[];
  flags_for_ca: Notice[];
  old: Computation;
  new: Computation;
  comparison: { lower_regime: "old" | "new"; difference: ApiMoney };
  paid_so_far: ApiMoney | null;
  remaining_or_refund: ApiMoney | null;
  expected_refund: boolean;
}

export interface DeductionItem {
  source_ref: { module: string; kind: string; id: string; label?: string };
  label: string;
  amount: ApiMoney;
  state: string;
}

export interface DeductionSection {
  section: string;
  name: string;
  regimes: string[];
  limit: ApiMoney | null;
  claimed: ApiMoney;
  allowed: ApiMoney;
  excess: ApiMoney;
  room: ApiMoney | null;
  items: DeductionItem[];
}

export interface Instalment {
  id: string;
  sequence: number;
  due_date: string;
  cumulative_percent: string;
  cumulative_due: ApiMoney;
  paid: ApiMoney;
  shortfall: ApiMoney;
  past_due: boolean;
  interest_estimate: ApiMoney | null;
  obligation_ref: { id: string } | null;
}

export interface AdvanceSchedule {
  applies: boolean;
  reason: string | null;
  label: string;
  instalments: Instalment[];
}

export interface AisItem {
  id: string;
  category: string;
  source_name: string;
  reported_amount: ApiMoney;
  platform_amount: ApiMoney | null;
  match_status: "matched" | "differs" | "missing_in_platform";
  suggestion: string | null;
  explained: boolean;
  note: string | null;
}

export interface AisImport {
  id: string;
  kind: string;
  financial_year: number;
  status: string;
  item_count: number;
  counts: { matched: number; differs: number; missing_in_platform: number; unexplained: number };
}

export interface WhatIfResult {
  scenario_label: string;
  regimes: {
    regime: string;
    base_tax: ApiMoney;
    scenario_tax: ApiMoney;
    change: ApiMoney;
    unavailable_items: string[];
  }[];
  lower_regime_base: string;
  lower_regime_scenario: string;
  lower_regime_changed: boolean;
  no_benefit: { label: string; amount: ApiMoney; reason: string }[];
}

export interface RuleSetVersion extends RuleSetRef {
  published_at: string;
  change_summary: string;
  approved_at: string | null;
  ca_verifications: { id: string; verifier_name: string; verified_on: string }[];
}

export interface Draft {
  id: string;
  assessment_year: number;
  status: string;
  schema_errors: string[];
  rules_without_source: string[];
  examples: { name: string; passed: boolean }[];
}

export interface Person {
  id: string;
  name: string;
}

const REGIME_WORDS = { old: "old regime", new: "new regime" } as const;
export function regimeWords(regime: "old" | "new"): string {
  return REGIME_WORDS[regime];
}

const STATUS_WORDS: Record<string, string> = {
  derived: "From your records",
  owner_entered: "Entered by you",
  needs_confirmation: "Please confirm",
};
export function statusWords(status: string): string {
  return STATUS_WORDS[status] ?? "Estimate";
}

const APPROVAL_WORDS: Record<string, string> = {
  owner_approved: "Approved by the household owner",
  owner_approved_ca_verified: "Approved, and verified by a chartered accountant",
  revoked: "Approval withdrawn",
  none: "Not approved",
};
export function approvalWords(state: string): string {
  return APPROVAL_WORDS[state] ?? state;
}

/** "2090" → "2090-91". */
export function yearLabel(fy: number): string {
  return `${fy}-${String((fy + 1) % 100).padStart(2, "0")}`;
}

/** The year a person is most likely planning: April to March, as in India. */
export function currentFinancialYear(today: Date): number {
  return today.getMonth() >= 3 ? today.getFullYear() : today.getFullYear() - 1;
}
