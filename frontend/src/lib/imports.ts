import type { components } from "@/lib/api/schema";
import { csrfToken, newIdempotencyKey } from "@/lib/api/client";

export type ImportSummary = components["schemas"]["ImportSummary"];
export type ImportDetail = components["schemas"]["ImportDetail"];
export type ExtractedLine = components["schemas"]["ExtractedLine"];
export type ReviewItem = components["schemas"]["ReviewItem"];

/** What the owner sees for each import state. An icon is added by the badge, never colour alone. */
export const STATE_WORDS: Record<string, string> = {
  received: "Received",
  reading: "Reading",
  needs_review: "Needs you",
  ready: "Verified, ready to post",
  posting: "Posting",
  posted: "Posted",
  duplicate: "Already imported",
  failed: "Couldn't read",
  undone: "Undone",
};

export const REASON_WORDS: Record<string, string> = {
  password_needed: "Password needed",
  account_needed: "Choose the account",
  account_ambiguous: "Which account?",
  format_unrecognised: "Format not recognised",
  reader_needs_fix: "Reader missed lines",
  gate_failed: "Doesn't add up",
  duplicates_to_decide: "Possible duplicates",
  locked_period: "Month is locked",
  scanned_uncertain: "Read from a scan",
  overlap_mismatch: "Overlaps an earlier statement",
  opening_gap: "Opening balance differs",
  opening_balance_needed: "Balances needed",
  lines_outside_period: "Lines outside the period",
  alert_account_unknown: "Alert account unknown",
  ai_read_review: "Read by your AI provider",
};

export const DUP_WORDS: Record<string, string> = {
  new: "New",
  already_imported: "Already imported",
  proposed_match: "Looks like an entry you typed",
  matched_manual: "Matches your entry",
  matched_alert: "Matches an alert",
  ambiguous: "Could be several entries",
  outside_period: "Outside the period",
};

/** "30 Nov 2026", or "Not read" when the statement did not give a date (never guessed). */
export function shortDate(value: string | null | undefined): string {
  if (!value) return "Not read";
  const d = new Date(`${value.slice(0, 10)}T00:00:00Z`);
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export async function call<T = unknown>(
  path: string,
  method: "GET" | "POST" | "PATCH" | "PUT" | "DELETE",
  body?: unknown,
): Promise<{ ok: boolean; status: number; data: T & { detail?: string } }> {
  const headers: Record<string, string> = { "X-CSRFToken": csrfToken() };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method === "POST") headers["Idempotency-Key"] = newIdempotencyKey();
  const response = await fetch(`/api/v1${path}`, {
    method,
    credentials: "same-origin",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = (await response.json().catch(() => ({}))) as T & { detail?: string };
  return { ok: response.ok, status: response.status, data };
}

/** This month as "2026-10" for the overview. */
export function monthOf(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}
