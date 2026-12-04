import type { ReactNode } from "react";

import { ForecastNav } from "@/components/forecast/ForecastNav";

export default function ForecastLayout({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-4">
      <ForecastNav />
      {children}
    </div>
  );
}
