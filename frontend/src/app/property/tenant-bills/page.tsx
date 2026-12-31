import type { Metadata } from "next";
import { Suspense } from "react";

import { TenantBillsScreen } from "@/components/properties/PortfolioScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Tenant bills" };

export default function Page() {
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <TenantBillsScreen />
    </Suspense>
  );
}
