import type { ReactNode } from "react";

import { TaxNav } from "@/components/tax/TaxNav";

export default function TaxLayout({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-4">
      <TaxNav />
      {children}
    </div>
  );
}
