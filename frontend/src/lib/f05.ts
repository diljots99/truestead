import { csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import type { ApiMoney } from "@/lib/format/money";

/** Calls to the categorisation, budgets and insights endpoints (F05). */
export type Result<T> = { ok: true; data: T } | { ok: false; message: string };

export function inr(amount: string): ApiMoney {
  return { amount, currency: "INR" };
}

/**
 * One call from the browser: same-origin, session and CSRF cookie, an Idempotency-Key on every
 * change. Failures come back as plain words, never a bare status code.
 */
export async function f05<T>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
  fallback = "Something went wrong. Try again.",
): Promise<Result<T>> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET") {
    headers["X-CSRFToken"] = csrfToken();
    headers["Idempotency-Key"] = newIdempotencyKey();
  }
  if (body !== undefined) headers["Content-Type"] = "application/json";
  try {
    const response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => null);
      return { ok: false, message: problemText(problem, fallback) };
    }
    const data = response.status === 204 ? null : await response.json();
    return { ok: true, data: data as T };
  } catch {
    return { ok: false, message: fallback };
  }
}

export interface CategoryChoice {
  category_id: string;
  name: string;
}

export interface TriageSuggestion {
  id: string;
  category_id: string | null;
  confidence: string;
  reason: string;
}

export interface TriageItem {
  line_id: string;
  entry_id: string;
  date: string;
  description: string;
  amount: string;
  side: string;
  payee: { id: string; name: string } | null;
  same_payee_count: number;
  locked: boolean;
  suggestion: TriageSuggestion | null;
  choices: CategoryChoice[];
}

/** What the engine's confidence means, in words. The number is shown beside it, never alone. */
export function confidenceWords(value: string): string {
  const n = Number(value);
  if (n >= 0.9) return "High confidence";
  if (n >= 0.6) return "Medium confidence";
  return "Low confidence";
}

export const CONDITION_WORDS: Record<string, string> = {
  upi_id_equals: "UPI ID is",
  payee_equals: "Payee is",
  payee_contains: "Payee contains",
  narration_contains: "Description contains",
  account_is: "Account is",
  direction_is: "Direction is",
  amount_between: "Amount between",
};

export interface Condition {
  kind: string;
  value?: string;
  min?: string;
  max?: string;
}

/** A condition read back in plain words, for rule lists and explanations. */
export function conditionText(c: Condition): string {
  if (c.kind === "amount_between") {
    if (c.min && c.max) return `Amount between ₹${c.min} and ₹${c.max}`;
    return c.min ? `Amount at least ₹${c.min}` : `Amount at most ₹${c.max ?? ""}`;
  }
  const word = CONDITION_WORDS[c.kind] ?? c.kind;
  return `${word} “${c.value ?? ""}”`;
}

/** Category rows from the API reduced to the choices a person can pick (active, not "Uncategorised"). */
export function categoryChoices(
  rows: { id?: string; name?: string; active?: boolean; is_uncategorised?: boolean }[],
): CategoryChoice[] {
  return rows
    .filter((c) => c.active !== false && !c.is_uncategorised)
    .map((c) => ({ category_id: c.id ?? "", name: c.name ?? "" }));
}

/** The first day of the month containing an ISO date, and its last day: "2026-11-30" → 2026-11-01 to 2026-11-30. */
export function monthBounds(iso: string): { from: string; to: string } {
  const [y, m] = iso.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return { from: `${y}-${pad(m)}-01`, to: `${y}-${pad(m)}-${pad(last)}` };
}
