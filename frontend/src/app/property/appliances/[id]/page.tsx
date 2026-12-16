import type { Metadata } from "next";
import { Suspense } from "react";

import { ApplianceDetail } from "@/components/properties/AssetLogScreens";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Appliance" };

export default async function Page({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ tab?: string }> }) {
  const { id } = await params;
  const { tab } = await searchParams;
  return (
    <Suspense fallback={<Skeleton label="Loading this appliance" rows={4} />}>
      <ApplianceDetail id={id} tab={tab ?? "summary"} />
    </Suspense>
  );
}
