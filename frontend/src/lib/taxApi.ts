import "server-only";

import { serverGet } from "@/lib/bff";

/** GET a tax endpoint. Null when the call fails (including "no approved rules yet"). */
export function taxGet<T>(path: string): Promise<T | null> {
  return serverGet<T>(`/tax${path}`);
}

export interface TaxContext {
  person: string | null;
  year: number;
}

/** Which person and year a tax page is about: from the address, else the first person you can see. */
export async function taxContext(params: Promise<{ person?: string; year?: string }>): Promise<TaxContext> {
  const { person, year } = await params;
  const { currentFinancialYear } = await import("@/lib/tax");
  let chosen = person ?? null;
  if (!chosen) {
    const people = await serverGet<{ results?: { id: string }[] }>("/people");
    chosen = people?.results?.[0]?.id ?? null;
  }
  return { person: chosen, year: year ? Number(year) : currentFinancialYear(new Date()) };
}
