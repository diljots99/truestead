import type { Metadata } from "next";
import { Suspense } from "react";

import { NoRuleSet } from "@/components/tax/NoRuleSet";
import { EstimateLabel } from "@/components/tax/EstimateLabel";
import { RegimeComparison } from "@/components/tax/RegimeComparison";
import { Alert } from "@/components/ui/Alert";
import { TaxOverviewBody } from "@/components/plan/TaxBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Estimate } from "@/lib/tax";
import { taxContext, taxGet } from "@/lib/taxApi";

export const metadata: Metadata = { title: "Your tax estimate" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  const { person, year } = await taxContext(params);
  const estimate = person
    ? await taxGet<Estimate>(`/people/${person}/estimate?financial_year=${year}`)
    : null;
  if (!estimate) return <NoRuleSet />;
  if (await newDesignOn()) return <TaxOverviewBody estimate={estimate} />;
  return (
    <div className="space-y-4">
      <EstimateLabel
        label={estimate.label}
        ruleSet={estimate.rule_set}
        basisDate={estimate.basis_date}
        reasons={estimate.provisional_reasons}
      />
      {estimate.needs_confirmation.map((n) => (
        <Alert key={n.message} tone="warning" title="Please confirm">
          {n.message}
        </Alert>
      ))}
      <RegimeComparison estimate={estimate} />
      {estimate.flags_for_ca.length > 0 ? (
        <section className="space-y-2">
          <h2 className="font-medium">Worth raising with your chartered accountant</h2>
          {estimate.flags_for_ca.map((f) => (
            <Alert key={f.message} tone="info" title={f.message} />
          ))}
        </section>
      ) : null}
    </div>
  );
}

export default async function Page({ searchParams }: { searchParams: Params }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Your tax estimate</h1>
      {newDesign ? null : (
        <p className="max-w-reading text-fg-secondary">
        An estimate under both regimes, from what Truestead already knows. It does not file anything.
        </p>
      )}
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
