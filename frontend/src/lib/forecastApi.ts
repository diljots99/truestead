import "server-only";

import { serverGet } from "@/lib/bff";

/** GET a forecast endpoint. Null when there is no forecast yet or the call fails. */
export function forecastGet<T>(path: string): Promise<T | null> {
  return serverGet<T>(`/forecast${path}`);
}
