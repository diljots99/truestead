import "server-only";

import { serverGet } from "@/lib/bff";

/** GET a credit endpoint as the signed-in user; null when it fails. */
export function creditGet<T>(path: string): Promise<T | null> {
  return serverGet<T>(`/credit${path}`);
}
