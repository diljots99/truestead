import type { components } from "@/lib/api/schema";

export interface CategoryOption {
  id: string;
  name: string;
  kind: string;
  active: boolean;
}

/**
 * Categories a person can pick. "Uncategorised" is left out: forms offer it as their own empty
 * choice ("Uncategorised: decide later"), so listing it again would show it twice.
 */
export function categoryOptions(rows: components["schemas"]["Category"][]): CategoryOption[] {
  return rows
    .filter((c) => !c.is_uncategorised)
    .map((c) => ({
      id: c.id ?? "",
      name: c.name ?? "",
      kind: c.kind ?? "expense",
      active: c.active ?? true,
    }));
}

/** Problem-details text from an API error, or a plain fallback. Never a bare error code. */
export function problemText(error: unknown, fallback: string): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  return typeof detail === "string" && detail ? detail : fallback;
}
