import type { Metadata } from "next";
import { Suspense } from "react";

import { RentScreen } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Rent collection" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <RentScreen />
    </Suspense>
  );
}
