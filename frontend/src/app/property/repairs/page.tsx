import type { Metadata } from "next";
import { Suspense } from "react";

import { RepairsScreen } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Repairs" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <RepairsScreen />
    </Suspense>
  );
}
