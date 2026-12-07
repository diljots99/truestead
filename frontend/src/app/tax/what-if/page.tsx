import type { Metadata } from "next";
import { Suspense } from "react";

import { NoRuleSet } from "@/components/tax/NoRuleSet";
import { WhatIfPanel } from "@/components/tax/WhatIfPanel";
import { Skeleton } from "@/components/ui/Skeleton";
import type { DeductionSection } from "@/lib/tax";
import { taxContext, taxGet } from "@/lib/taxApi";

export const metadata: Metadata = { title: "What if" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  const { person, year } = await taxContext(params);
  const data = person
    ? await taxGet<{ items: DeductionSection[] }>(`/people/${person}/deductions?financial_year=${year}`)
    : null;
  if (!data || !person) return <NoRuleSet />;
  const sections = data.items
    .filter((s) => s.section !== "possibly_eligible")
    .map((s) => ({ id: s.section, name: s.name }));
  return <WhatIfPanel person={person} year={year} sections={sections} />;
}

export default function Page({ searchParams }: { searchParams: Params }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What if</h1>
      <p className="max-w-reading text-fg-secondary">
        Try a deduction or extra income and see the effect. Nothing is saved.
      </p>
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
