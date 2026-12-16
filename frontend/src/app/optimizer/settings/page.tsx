import type { Metadata } from "next";
import { Suspense } from "react";

import { RankingSettings, TaxInputForm } from "@/components/optimizer/SettingsForms";
import { PrepaySettingsBody } from "@/components/plan/OptimizerBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import { type Objective, assessmentYear } from "@/lib/optimizer";
import { optimizerGet } from "@/lib/optimizerApi";

export const metadata: Metadata = { title: "Prepayment settings" };

async function SettingsView() {
  const settings = await optimizerGet<{ objective_ranking: Objective[]; person_id: string }>("/settings");
  if (settings && (await newDesignOn())) {
    return <PrepaySettingsBody ranking={settings.objective_ranking} personId={settings.person_id} assessmentYear={assessmentYear(new Date())} />;
  }
  return (
    <div className="space-y-8">
      {settings ? (
        <section className="space-y-3">
          <h2 className="font-medium">Your usual order</h2>
          <RankingSettings initial={settings.objective_ranking} />
        </section>
      ) : null}
      {settings ? (
        <section className="space-y-3">
          <h2 className="font-medium">Tax details</h2>
          <p className="text-sm text-fg-secondary">
            Used to work out what a loan really costs after any tax benefit. Until the tax planner is here,
            enter them yourself.
          </p>
          <TaxInputForm personId={settings.person_id} assessmentYear={assessmentYear(new Date())} />
        </section>
      ) : null}
    </div>
  );
}

export default function OptimizerSettingsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Prepayment settings</h1>
      <Suspense fallback={<Skeleton label="Loading your settings" rows={4} />}>
        <SettingsView />
      </Suspense>
    </div>
  );
}
