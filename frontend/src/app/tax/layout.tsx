import type { ReactNode } from "react";

import { TaxNav } from "@/components/tax/TaxNav";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export default async function TaxLayout({ children }: { children: ReactNode }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      {newDesign ? null : <TaxNav />}
      {children}
    </div>
  );
}
