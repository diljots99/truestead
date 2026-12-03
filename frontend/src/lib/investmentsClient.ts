import { csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";

export interface SendResult {
  ok: boolean;
  data?: unknown;
  problem?: string;
}

/** Send a JSON change to /api/v1/investments{path}. A retry of the same action reuses `key`. */
export async function sendInvestments(
  method: "POST" | "PUT" | "PATCH",
  path: string,
  body: unknown,
  key: string = newIdempotencyKey(),
): Promise<SendResult> {
  try {
    const response = await fetch(`/api/v1/investments${path}`, {
      method,
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        "Idempotency-Key": key,
      },
      body: JSON.stringify(body),
    });
    const data: unknown = await response.json().catch(() => ({}));
    if (response.ok) return { ok: true, data };
    return { ok: false, problem: problemText(data, "That wasn't saved. Try again.") };
  } catch {
    return { ok: false, problem: "The connection dropped. Check it and try again." };
  }
}

export interface InstrumentHit {
  id: string;
  name: string;
  kind: string;
  identifier_type: string;
  identifier: string;
}

/** Search the shared instrument list; an empty list when the search fails. */
export async function searchInstruments(text: string): Promise<InstrumentHit[]> {
  try {
    const response = await fetch(`/api/v1/investments/instruments?q=${encodeURIComponent(text)}`, {
      credentials: "same-origin",
    });
    if (!response.ok) return [];
    return ((await response.json()) as { results: InstrumentHit[] }).results;
  } catch {
    return [];
  }
}
