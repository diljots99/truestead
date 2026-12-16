import type { Metadata } from "next";
import { Suspense } from "react";

import { TenantsScreen } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Tenants" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <TenantsScreen />
    </Suspense>
  );
}
