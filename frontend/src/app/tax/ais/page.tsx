import type { Metadata } from "next";
import { Suspense } from "react";

import { AisMatchList } from "@/components/tax/AisMatchList";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { AisImport, AisItem } from "@/lib/tax";
import { taxContext, taxGet } from "@/lib/taxApi";

export const metadata: Metadata = { title: "AIS and 26AS" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  const { person, year } = await taxContext(params);
  const imports = person
    ? await taxGet<{ items: AisImport[] }>(`/people/${person}/ais-imports?financial_year=${year}`)
    : null;
  const first = imports?.items[0];
  if (!first) {
    return (
      <Alert tone="info" title="No AIS or 26AS has been read for this year">
        Add the statement to your documents first; it is read here once it is there.
      </Alert>
    );
  }
  const rec = await taxGet<{ items: AisItem[] }>(`/ais-imports/${first.id}/reconciliation`);
  return <AisMatchList items={rec?.items ?? []} />;
}

export default function Page({ searchParams }: { searchParams: Params }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">AIS and 26AS</h1>
      <p className="max-w-reading text-fg-secondary">
        Each line in your tax statements, matched to what Truestead already holds.
      </p>
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
