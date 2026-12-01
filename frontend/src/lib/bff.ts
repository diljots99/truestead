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
  const client = createClient<paths>({
    baseUrl: `${API_BASE_URL}/api/v1`,
    headers: { cookie: cookieHeader, "X-CSRFToken": csrf, Referer: API_BASE_URL },
  });
  // An expired or invalid session: go to sign-in rather than showing "couldn't load" on every page.
  client.use({
    async onResponse({ response }) {
      if (response.status === 403 || response.status === 401) {
        const problem = (await response.clone().json().catch(() => null)) as { code?: string } | null;
        if (problem?.code === "not_authenticated") redirect(SIGN_IN_PATH);
      }
      return response;
    },
  });
  return client;
}
