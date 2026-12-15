import type { Metadata } from "next";
import { Suspense } from "react";

import { AppliancesScreen } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Appliances" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <AppliancesScreen />
    </Suspense>
  );
}
