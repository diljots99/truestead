import type { ReactNode } from "react";

import { InsuranceNav } from "@/components/insurance/InsuranceNav";

export default function InsuranceLayout({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-4">
      <InsuranceNav />
      {children}
    </div>
  );
}
