import "server-only";

import { serverApi } from "@/lib/bff";

/**
 * GET a cards endpoint as the signed-in user. The responses are typed here (lib/cards.ts), not by
 * the OpenAPI schema, because the contract's response shapes are still being reconciled with the
 * implementation (docs/pending-work.md, F19).
 */
export async function cardsGet<T>(path: string, query?: Record<string, string>): Promise<T | null> {
  const api = await serverApi();
  const { data } = await (
    api.GET as unknown as (
      path: string,
      init: { params: { query?: Record<string, string> } },
    ) => Promise<{ data?: unknown }>
  )(path, { params: { query } });
  return (data as T | undefined) ?? null;
}
