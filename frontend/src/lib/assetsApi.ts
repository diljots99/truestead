import "server-only";

import { serverApi } from "@/lib/bff";

/** GET an asset-register endpoint as the signed-in user; null when it can't be read. */
export async function assetsGet<T>(path: string, query?: Record<string, string>): Promise<T | null> {
  const api = await serverApi();
  const { data } = await (
    api.GET as unknown as (
      path: string,
      init: { params: { query?: Record<string, string> } },
    ) => Promise<{ data?: unknown }>
  )(path, { params: { query } });
  return (data as T | undefined) ?? null;
}
