import type { Metadata } from "next";

import { DriftTable } from "@/components/investments/DriftTable";
import { AllocationChart } from "@/components/investments/AllocationChart";
import { TargetEditor } from "@/components/investments/TargetEditor";
import { requestToday } from "@/lib/today";
import { Alert } from "@/components/ui/Alert";
import type { AllocationView } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";

export const metadata: Metadata = { title: "Allocation" };

export default async function AllocationPage() {
  const allocation = await investmentsGet<AllocationView>("/investments/allocation");
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Allocation</h1>
      {allocation ? (
        <>
          <AllocationChart allocation={allocation} />
          <DriftTable drift={allocation.drift} />
          <TargetEditor today={await requestToday()} current={allocation.target} />
        </>
      ) : (
        <Alert tone="danger" title="Couldn't load your allocation">
          Try again in a moment.
        </Alert>
      )}
    </main>
  );
}
