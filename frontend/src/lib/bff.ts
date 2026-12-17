import "server-only";

import createClient from "openapi-fetch";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import type { paths } from "./api/schema";
import { SIGN_IN_PATH } from "./auth";

const API_BASE_URL = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";

/**
 * Server-side client for Server Components and Server Actions: calls Django directly and forwards
 * the signed-in user's session cookie (backend-for-frontend, research R10). Pages that use it must
 * render inside <Suspense>, because reading cookies makes the content request-time (Next.js 16).
 */
export async function serverApi() {
  const jar = await cookies();
  const cookieHeader = jar
    .getAll()
    .filter((c) => c.name === "sessionid" || c.name === "csrftoken")
    .map((c) => `${c.name}=${c.value}`)
    .join("; ");
  const csrf = jar.get("csrftoken")?.value ?? "";
  return createClient<paths>({
    baseUrl: `${API_BASE_URL}/api/v1`,
    headers: { cookie: cookieHeader, "X-CSRFToken": csrf, Referer: API_BASE_URL },
    // An expired or invalid session: go to sign-in rather than showing "couldn't load" on every page.
    // This wraps fetch instead of using a middleware: openapi-fetch gives each middleware call a
    // Math.random() id, which Next.js rejects while prerendering.
    fetch: async (request) => {
      const response = await fetch(request);
      if (response.status === 403 || response.status === 401) {
        const problem = (await response
          .clone()
          .json()
          .catch(() => null)) as { code?: string } | null;
        if (problem?.code === "not_authenticated") redirect(SIGN_IN_PATH);
      }
      return response;
    },
  });
}

/**
 * A GET from Django for pages whose endpoints are not in the generated client (F05). Returns the
 * JSON, or null when the call fails, so the page can show "couldn't load" in words.
 */
export async function serverGet<T>(path: string): Promise<T | null> {
  const jar = await cookies();
  const cookieHeader = jar
    .getAll()
    .filter((c) => c.name === "sessionid" || c.name === "csrftoken")
    .map((c) => `${c.name}=${c.value}`)
    .join("; ");
  const response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
    headers: { cookie: cookieHeader, Accept: "application/json" },
    cache: "no-store",
  });
  if (response.status === 401 || response.status === 403) {
    const problem = (await response
      .clone()
      .json()
      .catch(() => null)) as { code?: string } | null;
    if (problem?.code === "not_authenticated") redirect(SIGN_IN_PATH);
  }
  return response.ok ? ((await response.json()) as T) : null;
}
