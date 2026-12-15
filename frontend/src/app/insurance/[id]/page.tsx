import type { Metadata } from "next";
import { Suspense } from "react";

import { DueList } from "@/components/insurance/DueList";
import { StatusBadge } from "@/components/insurance/StatusBadge";
import { WaitingPeriodTimeline } from "@/components/insurance/WaitingPeriodTimeline";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { displayDate } from "@/lib/dates";
import { type DueRow, inr, type PolicyDetail, policyTypeLabel } from "@/lib/insurance";
import { insuranceGet } from "@/lib/insuranceApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { PolicyScreen } from "@/components/wealth/InsuranceScreens";

export const metadata: Metadata = { title: "Policy" };

async function View({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const policy = await insuranceGet<PolicyDetail>(`/policies/${id}`);
  if (!policy) {
    return (
      <Alert tone="danger" title="Couldn't load this policy">
        It may not exist, or you may not have access to it.
      </Alert>
    );
  }
  const premiums = await insuranceGet<{ dues: DueRow[] }>(`/policies/${id}/premiums`);
  if (await newDesignOn()) {
    return <PolicyScreen policy={policy} waiting={policy.waiting_periods ?? []} premiums={<DueList dues={premiums?.dues ?? []} />} />;
  }
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="font-serif text-3xl font-semibold">
          {policy.insurer_name}
          {policy.plan_name ? `, ${policy.plan_name}` : ""}
        </h1>
        <StatusBadge status={policy.status} label={policy.status_label} />
      </div>
      <p>
        {policyTypeLabel(policy.policy_type)}, sum insured <Money value={inr(policy.sum_assured)} />
        {policy.term_end_date ? `, term ends ${displayDate(policy.term_end_date)}` : ""}
      </p>
      {policy.nominee_note ? <p className="text-fg-secondary">{policy.nominee_note}</p> : null}
      <section aria-labelledby="waiting" className="space-y-2">
        <h2 id="waiting" className="text-xl font-semibold">
          Waiting periods
        </h2>
        <WaitingPeriodTimeline periods={policy.waiting_periods ?? []} />
      </section>
      <section aria-labelledby="premiums" className="space-y-2">
        <h2 id="premiums" className="text-xl font-semibold">
          Premiums
        </h2>
        <DueList dues={premiums?.dues ?? []} />
      </section>
    </div>
  );
}

export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading policy" rows={5} />}>
      <View params={params} />
    </Suspense>
  );
}
