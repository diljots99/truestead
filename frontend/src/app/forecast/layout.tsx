import type { ReactNode } from "react";

import { ForecastNav } from "@/components/forecast/ForecastNav";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export default async function ForecastLayout({ children }: { children: ReactNode }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      {newDesign ? null : <ForecastNav />}
      {children}
    </div>
  );
}
