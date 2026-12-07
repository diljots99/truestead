import type { ReactNode } from "react";

import { CreditNav } from "@/components/credit/CreditNav";

export default function CreditLayout({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-4">
      <CreditNav />
      {children}
    </div>
  );
}
