"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { SIGN_IN_PATH } from "@/lib/auth";

import { AppShell } from "./AppShell";

/** The sign-in page stands alone: no sidebar or navigation for someone who is not signed in. */
export function ShellGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (pathname === SIGN_IN_PATH) return <>{children}</>;
  return <AppShell>{children}</AppShell>;
}
