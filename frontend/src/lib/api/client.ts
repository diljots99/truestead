import createClient from "openapi-fetch";

import type { paths } from "./schema";

/**
 * Browser client: same-origin calls to /api/v1 (rewritten to Django). Session and CSRF cookies are
 * sent automatically; nothing is stored in browser storage (research R10).
 */
export const api = createClient<paths>({ baseUrl: "/api/v1", credentials: "same-origin" });

/** A fresh Idempotency-Key for every creating POST (FR-036). Reuse it when retrying. */
export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

/** Reads Django's CSRF cookie so unsafe requests can send the X-CSRFToken header. */
export function csrfToken(cookie: string = typeof document === "undefined" ? "" : document.cookie): string {
  const match = cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}
