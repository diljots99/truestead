import type { Metadata } from "next";
import { Suspense } from "react";

import { ConnectorConsent } from "@/components/imports/ConnectorConsent";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Assistant access" };

async function Grants() {
  const api = await serverApi();
  const list = await api.GET("/assistant/grants");
  return <ConnectorConsent grants={(list.data ?? []) as never} />;
}

export default function AssistantPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Assistant access</h1>
      <Suspense fallback={<Skeleton label="Loading assistant access" rows={3} />}>
        <Grants />
      </Suspense>
    </div>
  );
}
