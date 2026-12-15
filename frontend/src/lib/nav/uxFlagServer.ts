import "server-only";

import { cookies } from "next/headers";

import { isUxFlagOn, UX_FLAG_COOKIE } from "./uxFlag";

/** True when this person switched the new design on (specs/026). Pages use it to pick the new layout. */
export async function newDesignOn(): Promise<boolean> {
  return isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
}
