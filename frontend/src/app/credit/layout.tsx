import type { ReactNode } from "react";

import { newDesignOn } from "@/lib/nav/uxFlagServer";

import { CreditNav } from "@/components/credit/CreditNav";

export default async function CreditLayout({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-4">
      {(await newDesignOn()) ? null : <CreditNav />}
      {children}
    </div>
  );
}
