import type { Metadata } from "next";
import { Suspense } from "react";

import { PropertyOverview } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Property overview" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <PropertyOverview />
    </Suspense>
  );
}
