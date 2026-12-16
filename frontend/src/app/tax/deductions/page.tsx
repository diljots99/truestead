import type { Metadata } from "next";
import { Suspense } from "react";

import { DeductionRoomBar } from "@/components/tax/DeductionRoomBar";
import { NoRuleSet } from "@/components/tax/NoRuleSet";
import { DeductionsBody } from "@/components/plan/TaxBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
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
  if (await newDesignOn()) return <DeductionsBody sections={data.items} />;
  return (
    <div className="space-y-4">
      {data.items.map((s) => (
        <DeductionRoomBar key={s.section} section={s} />
      ))}
    </div>
  );
}

export default async function Page({ searchParams }: { searchParams: Params }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Deductions</h1>
      {newDesign ? null : (
        <p className="max-w-reading text-fg-secondary">
        How much of the limit of each section you have used, and what could still count.
        </p>
      )}
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
