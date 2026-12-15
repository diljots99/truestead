import { cookies } from "next/headers";
import type { ReactNode } from "react";

import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";

import { ShellGate } from "./ShellGate";

/** Reads the design switch for this request and picks the frame. Off (no cookie) is exactly today's app. */
export async function ShellSwitch({ children }: { children: ReactNode }) {
  const jar = await cookies();
  return <ShellGate newDesign={isUxFlagOn(jar.get(UX_FLAG_COOKIE)?.value)}>{children}</ShellGate>;
}
