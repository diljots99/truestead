"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { NavShell } from "@/components/shell/NavShell";
import { SIGN_IN_PATH } from "@/lib/auth";

import { AppShell } from "./AppShell";

/**
 * The sign-in page stands alone: no sidebar or navigation for someone who is not signed in.
 * Everyone else gets the old frame, or the new one when they switched it on (specs/026 FR-002).
 */
export function ShellGate({ children, newDesign = false }: { children: ReactNode; newDesign?: boolean }) {
  const pathname = usePathname();
  if (pathname === SIGN_IN_PATH) return <>{children}</>;
  return newDesign ? <NavShell>{children}</NavShell> : <AppShell>{children}</AppShell>;
}
