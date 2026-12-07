import "server-only";

import { serverGet } from "@/lib/bff";

/** GET an optimizer endpoint. Null when the call fails. */
export function optimizerGet<T>(path: string): Promise<T | null> {
  return serverGet<T>(`/optimizer${path}`);
}
