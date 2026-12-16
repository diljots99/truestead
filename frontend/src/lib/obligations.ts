/** Bills and obligations wording and response shapes (F08). Plain words: DESIGN_RULES.md "Voice". */
import type { ApiMoney } from "@/lib/format/money";

export const STATUS_WORDS: Record<string, string> = {
  expected: "Expected",
  received: "Bill received",
  due_soon: "Due soon",
  overdue: "Overdue",
  paid: "Paid",
  partly_paid: "Partly paid",
  paid_in_advance: "Paid in advance",
  skipped: "Skipped",
  waived: "Waived",
  cancelled: "Cancelled",
};

export const CHANNEL_WORDS: Record<string, string> = {
  in_app: "In the app",
  email: "Email",
  web_push: "Browser notifications",
  telegram: "Telegram",
  whatsapp: "WhatsApp",
  sms: "Text message",
};

export const ALERT_TYPE_WORDS: Record<string, string> = {
  bill_reminder: "Bill reminders",
  overdue: "Overdue bills",
  low_balance: "Auto-debit warnings",
  renewal_trial: "Renewals and trials",
  subscription: "Subscription updates",
  budget: "Budget updates",
  unusual_spending: "Unusual spending",
  import_result: "Import results",
};

export function statusWords(status: string): string {
  return STATUS_WORDS[status] ?? "Unknown";
}

export interface UpcomingItem {
  id: string;
  obligation_id: string;
  payee_label: string;
  kind: string;
  due_date: string;
  amount: ApiMoney | null;
  recent_range: { low: ApiMoney; high: ApiMoney } | null;
  status: string;
  days_overdue: number | null;
  remainder: ApiMoney | null;
  paying_account_label: string | null;
  above_mandate_limit: boolean;
  period_start?: string | null;
  period_end?: string | null;
}

export interface UpcomingList {
  items: UpcomingItem[];
  known_total: ApiMoney;
  unknown_amount_count: number;
  next_cursor: string | null;
}

export interface SubscriptionItem {
  id: string;
  obligation_id: string;
  provider: string;
  plan: string | null;
  status: string;
  price: ApiMoney;
  frequency: string;
  next_renewal: string | null;
  trial_ends_on: string | null;
  annualised_cost: ApiMoney;
  open_alerts: { id: string; kind: string; detail: string }[];
}

export interface SubscriptionList {
  items: SubscriptionItem[];
  yearly_total: ApiMoney;
  next_cursor: string | null;
}

export interface ObligationItem {
  id: string;
  kind: string;
  payee_label: string;
  state: string;
  owned_by_other_feature: boolean;
  property_label: string | null;
  terms?: ObligationTermsView[];
}

export interface NotificationItem {
  id: string;
  title: string;
  body: string;
  deep_link: string;
  read: boolean;
  created_at: string;
}

export interface ChannelSetting {
  channel: string;
  availability: string;
  enabled: boolean;
  verified: boolean;
  address_hint: string | null;
  include_amounts: boolean;
  alert_types: string[];
  failing: boolean;
}

export interface NotificationSettings {
  channels: ChannelSetting[];
  quiet_start: string;
  quiet_end: string;
}

export interface CalendarMonth {
  month: string;
  days: { date: string; occurrences: UpcomingItem[] }[];
}

export interface OccurrenceDetailView extends UpcomingItem {
  state?: string;
  matches: { id: string; line_id?: string; amount: ApiMoney; how: string; state: string }[];
  proposals: { id: string; proposed_amount: ApiMoney; reasons: string[] }[];
  coverage: { periods_covered: number; effective_per_period: ApiMoney } | null;
  reminders: { due_at: string; state: string }[];
  bill: { status: string; reader: string | null } | null;
}

export interface DeliveryRow {
  alert_id: string;
  alert_type: string;
  channel: string;
  status: string;
  attempts: number;
  at: string;
  preview: string | null;
}

export const DELIVERY_WORDS: Record<string, string> = {
  sent: "Sent",
  failed: "Did not arrive",
  queued: "Waiting to send",
  cancelled: "Cancelled",
  skipped: "Skipped",
};

export const HORIZONS = [7, 30, 90] as const;

/** The month after or before `month` (YYYY-MM), for the calendar's previous and next links. */
export function shiftMonth(month: string, by: number): string {
  const [y, m] = month.split("-").map(Number);
  const index = y * 12 + (m - 1) + by;
  const year = Math.floor(index / 12);
  return `${year}-${String((index % 12) + 1).padStart(2, "0")}`;
}

export interface ObligationTermsView {
  amount: ApiMoney | null;
  amount_is_fixed: boolean;
  schedule_kind: string;
  interval_n: number | null;
  payment_method: string;
  responsible_person_id: string;
}

/** One payment: a bank line and the bills it settled (GET /bill-payments). */
export interface BillPayment {
  id: string;
  entry_id: string;
  date: string;
  account_label: string;
  method: string | null;
  reference: string;
  description: string;
  total: ApiMoney;
  applied: ApiMoney;
  not_applied: ApiMoney;
  state: "active" | "reversed";
  recorded_here: boolean;
  bills: {
    match_id: string;
    occurrence_id: string;
    payee_label: string;
    due_date: string;
    period_start: string | null;
    period_end: string | null;
    bill_amount: ApiMoney | null;
    applied: ApiMoney;
    status: string;
  }[];
}

export const KIND_WORDS: Record<string, string> = {
  bill: "Bill",
  emi: "Loan EMI",
  premium: "Insurance premium",
  tax: "Tax",
  fee: "Fee",
  maintenance: "Maintenance",
  other: "Other",
};

export function scheduleWords(kind: string, everyN: number | null = null): string {
  const words: Record<string, string> = {
    one_off: "Just once",
    weekly: "Every week",
    monthly: "Monthly",
    quarterly: "Every 3 months",
    half_yearly: "Every 6 months",
    yearly: "Every year",
  };
  if (kind === "every_n_months") return `Every ${everyN} months`;
  return words[kind] ?? "Unknown";
}
