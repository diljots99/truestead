import type { Metadata } from "next";
import { Suspense } from "react";

import { DeductionRoomBar } from "@/components/tax/DeductionRoomBar";
import { NoRuleSet } from "@/components/tax/NoRuleSet";
import { Skeleton } from "@/components/ui/Skeleton";
import type { DeductionSection } from "@/lib/tax";
import { taxContext, taxGet } from "@/lib/taxApi";

export const metadata: Metadata = { title: "Deductions" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  const { person, year } = await taxContext(params);
  const data = person
    ? await taxGet<{ items: DeductionSection[] }>(`/people/${person}/deductions?financial_year=${year}`)
    : null;
  if (!data) return <NoRuleSet />;
  return (
    <div className="space-y-4">
      {data.items.map((s) => (
        <DeductionRoomBar key={s.section} section={s} />
      ))}
    </div>
  );
}

export default function Page({ searchParams }: { searchParams: Params }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Deductions</h1>
      <p className="max-w-reading text-fg-secondary">
        How much of the limit of each section you have used, and what could still count.
      </p>
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
