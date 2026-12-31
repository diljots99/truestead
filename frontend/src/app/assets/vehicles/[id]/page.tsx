import type { Metadata } from "next";
import { Suspense } from "react";

import { VehicleDetail } from "@/components/properties/AssetLogScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Vehicle" };

export default async function Page({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ tab?: string }> }) {
  const { id } = await params;
  const { tab } = await searchParams;
  return (
    <Suspense fallback={<Skeleton label="Loading this vehicle" rows={4} />}>
      <VehicleDetail id={id} tab={tab ?? "summary"} />
    </Suspense>
  );
}
