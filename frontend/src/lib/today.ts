import { connection } from "next/server";

import { householdToday } from "@/lib/dates";

/**
 * The household's "today" for a Server Component.
 *
 * With Cache Components a page cannot read the clock while it is prerendered, because the shell would
 * freeze the date at build time. Waiting for the request first makes the page render per request.
 */
export async function requestToday(): Promise<string> {
  await connection();
  return householdToday();
}
