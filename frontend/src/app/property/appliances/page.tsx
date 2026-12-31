import type { Metadata } from "next";
import { Suspense } from "react";

import { AppliancesScreen } from "@/components/properties/AssetLogScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Appliances" };

export default async function Page({ searchParams }: { searchParams: Promise<{ f?: string }> }) {
  const { f } = await searchParams;
  return (
    <Suspense fallback={<Skeleton label="Loading" rows={4} />}>
      <AppliancesScreen filter={f} />
    </Suspense>
  );
}
