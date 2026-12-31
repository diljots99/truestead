import type { Metadata } from "next";
import { Suspense } from "react";

import { PackRequest } from "@/components/tax/PackRequest";
import { PackBody } from "@/components/plan/TaxBodies";
import type { Estimate } from "@/lib/tax";
import { taxGet } from "@/lib/taxApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import { taxContext } from "@/lib/taxApi";

export const metadata: Metadata = { title: "Pack for your CA" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  const { person, year } = await taxContext(params);
  if (!person) return <p>There is nobody to make a pack for yet.</p>;
  if (await newDesignOn()) {
    const estimate = await taxGet<Estimate>(`/people/${person}/estimate?financial_year=${year}`);
    return <PackBody person={person} year={year} estimate={estimate} />;
  }
  return <PackRequest person={person} year={year} />;
}

export default async function Page({ searchParams }: { searchParams: Params }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Pack for your CA</h1>
      {newDesign ? null : (
        <p className="max-w-reading text-fg-secondary">
        A summary your chartered accountant can open: figures, sections and flags.
        </p>
      )}
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
