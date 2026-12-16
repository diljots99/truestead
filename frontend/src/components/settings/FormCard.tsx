import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** The prototype's form card: one bordered surface that holds a settings form and its Save button. */
export function FormCard({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("max-w-reading space-y-4 rounded-card border border-line-subtle bg-surface p-4", className)}>{children}</div>;
}
