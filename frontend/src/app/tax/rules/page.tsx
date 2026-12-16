import type { Metadata } from "next";
import { Suspense } from "react";

import { RuleSetReview } from "@/components/tax/RuleSetReview";
import { Alert } from "@/components/ui/Alert";
import { RulesBody } from "@/components/plan/TaxBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Draft, RuleSetVersion } from "@/lib/tax";
import { taxContext, taxGet } from "@/lib/taxApi";

export const metadata: Metadata = { title: "Tax rules" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  await taxContext(params);
  const versions = await taxGet<{ items: RuleSetVersion[] }>("/rule-sets");
  if (!versions) {
    return (
      <Alert tone="danger" title="Couldn't load the tax rules">
        Try again in a moment.
      </Alert>
    );
  }
  const drafts = await taxGet<{ items: Draft[] }>("/rule-set-drafts");
  if (await newDesignOn()) return <RulesBody versions={versions.items} drafts={drafts?.items ?? []} owner={drafts !== null} />;
  return <RuleSetReview versions={versions.items} drafts={drafts?.items ?? []} owner={drafts !== null} />;
}

export default async function Page({ searchParams }: { searchParams: Params }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Tax rules</h1>
      {newDesign ? null : (
        <p className="max-w-reading text-fg-secondary">
        The rules each estimate uses. You approve them; nothing is estimated without approval.
        </p>
      )}
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
