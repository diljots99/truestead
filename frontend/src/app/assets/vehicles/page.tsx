import type { Metadata } from "next";
import { Suspense } from "react";

import { VehiclesScreen } from "@/components/properties/AssetLogScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Vehicles" };

export default function VehiclesPage() {
  return (
    <Suspense fallback={<Skeleton label="Loading your vehicles" rows={3} />}>
      <VehiclesScreen />
    </Suspense>
  );
}
