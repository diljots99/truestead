import "server-only";

import { serverApi } from "@/lib/bff";

/**
 * GET a bills or notifications endpoint as the signed-in user. Typed in lib/obligations.ts, not by
 * the generated schema, the same way the cards pages are (docs/pending-work.md, 008).
 */
export async function obligationsGet<T>(path: string, query?: Record<string, string>): Promise<T | null> {
  const api = await serverApi();
  const { data } = await (
    api.GET as unknown as (
      path: string,
      init: { params: { query?: Record<string, string> } },
    ) => Promise<{ data?: unknown }>
  )(path, { params: { query } });
  return (data as T | undefined) ?? null;
}

/** The household's people, for the "who pays it" choices. */
export async function householdPeople(): Promise<{ id: string; name: string }[]> {
  const people = await obligationsGet<{ items: { id: string; display_name: string }[] }>("/people");
  return (people?.items ?? []).map((p) => ({ id: p.id, name: p.display_name }));
}

/** Every page of a cursor list, or null when any page cannot be read. */
export async function obligationsGetAll<T>(path: string, query: Record<string, string> = {}): Promise<T[] | null> {
  const items: T[] = [];
  let cursor: string | null = null;
  do {
    const page: { items: T[]; next_cursor?: string | null } | null = await obligationsGet(
      path,
      cursor ? { ...query, cursor } : query,
    );
    if (!page) return null;
    items.push(...page.items);
    cursor = page.next_cursor ?? null;
  } while (cursor);
  return items;
}
