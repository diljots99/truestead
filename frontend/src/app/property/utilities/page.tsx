import type { Metadata } from "next";
import { Suspense } from "react";

import { UtilitiesScreen } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Utilities and meters" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <UtilitiesScreen />
    </Suspense>
  );
}
