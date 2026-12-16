import type { ReactNode } from "react";

import { newDesignOn } from "@/lib/nav/uxFlagServer";

import { InsuranceNav } from "@/components/insurance/InsuranceNav";

export default async function InsuranceLayout({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-4">
      {(await newDesignOn()) ? null : <InsuranceNav />}
      {children}
    </div>
  );
}
