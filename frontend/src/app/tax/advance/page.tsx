import type { Metadata } from "next";
import { Suspense } from "react";

import { AdvanceTaxTable } from "@/components/tax/AdvanceTaxTable";
import { NoRuleSet } from "@/components/tax/NoRuleSet";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { AdvanceSchedule } from "@/lib/tax";
import { taxContext, taxGet } from "@/lib/taxApi";

export const metadata: Metadata = { title: "Advance tax" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  const { person, year } = await taxContext(params);
  const schedule = person
    ? await taxGet<AdvanceSchedule>(`/people/${person}/advance-tax?financial_year=${year}`)
    : null;
  if (!schedule || !person) return <NoRuleSet />;
  return <AdvanceTaxTable schedule={schedule} person={person} year={year} newDesign={await newDesignOn()} />;
}

export default async function Page({ searchParams }: { searchParams: Params }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Advance tax</h1>
      {newDesign ? null : (
        <p className="max-w-reading text-fg-secondary">
        When instalments fall due and what is still short. Dates can be added to your bills.
        </p>
      )}
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
