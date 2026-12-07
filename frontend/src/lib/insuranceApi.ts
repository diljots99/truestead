import "server-only";

import { serverGet } from "@/lib/bff";

/** GET an insurance endpoint as the signed-in user; null when it fails. */
export function insuranceGet<T>(path: string): Promise<T | null> {
  return serverGet<T>(`/insurance${path}`);
}
