import type { ApiMoney } from "@/lib/format/money";

/** The asset register API shapes, typed here until the OpenAPI schema is regenerated (F15). */
export interface CurrentValueView {
  unknown: boolean;
  method: string | null;
  label: string;
  source: string | null;
  value_date: string | null;
  stale: boolean;
  status: string;
  value?: ApiMoney;
  reason?: string;
}

export interface CoverageView {
  status: "covered" | "expiring" | "expired" | "unknown";
  text: string;
  covered_until: string | null;
  has_cover: boolean;
}

export interface AssetView {
  id: string;
  name: string;
  category: string;
  brand: string | null;
  model: string | null;
  state: string;
  capitalised: boolean;
  serial_last4: string | null;
  purchase_date: string | null;
  seller: string | null;
  cost: ApiMoney | null;
  my_cost: ApiMoney | null;
  current_value: CurrentValueView;
  coverage: CoverageView;
  notes?: string | null;
}

export interface AssetTotals {
  cost: ApiMoney | null;
  value: ApiMoney | null;
  unknown_value_count: number;
  note: string;
}

export interface SuggestionView {
  id: string;
  line_id: string;
  amount: ApiMoney;
  entry_date: string;
  merchant: string;
  reason: string;
  state: string;
}

export interface DisposalPreview {
  cost: ApiMoney | null;
  proceeds: ApiMoney | null;
  ledger_result: ApiMoney | null;
  carried_value: ApiMoney | null;
  gain_loss: ApiMoney | null;
  gain_loss_known: boolean;
  labels: Record<string, string>;
}

export const CATEGORY_LABEL: Record<string, string> = {
  appliance: "Appliance",
  electronics: "Electronics",
  furniture: "Furniture",
  vehicle: "Vehicle",
  property: "Property",
  jewellery: "Jewellery",
  other: "Other",
};

export const COVERAGE_WORDS: Record<CoverageView["status"], string> = {
  covered: "Covered",
  expiring: "Expiring soon",
  expired: "Cover ended",
  unknown: "Unknown",
};

/** The word for a value's method. A depreciation estimate is always called an estimate. */
export function valueWords(value: CurrentValueView): string {
  if (value.unknown) return "Unknown";
  return value.label === "Estimate" ? "Estimate" : "Your valuation";
}
