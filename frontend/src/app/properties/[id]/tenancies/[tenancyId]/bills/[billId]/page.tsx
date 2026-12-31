import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Suspense } from "react";

import { TenantBillView } from "@/components/properties/TenancyScreens";
import { Skeleton } from "@/components/ui/Skeleton";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { redirect } from "next/navigation";

export const metadata: Metadata = { title: "Tenant bill" };

export default async function Page({ params }: { params: Promise<{ id: string; tenancyId: string; billId: string }> }) {
  const { id, tenancyId, billId } = await params;
  if (!isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) redirect(`/properties/${id}/tenancies/${tenancyId}`);
  return (
    <Suspense fallback={<Skeleton label="Loading this bill" rows={4} />}>
      <TenantBillView propertyId={id} tenancyId={tenancyId} billId={billId} />
    </Suspense>
  );
}
