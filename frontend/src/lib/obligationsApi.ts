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
