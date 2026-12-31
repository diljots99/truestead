import type { Metadata } from "next";
import { Suspense } from "react";

import { DepositsScreen } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Security deposits" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <DepositsScreen />
    </Suspense>
  );
}
