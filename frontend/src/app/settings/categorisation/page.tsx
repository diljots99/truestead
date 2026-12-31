import type { Metadata } from "next";
import { Suspense } from "react";

import { CategorisationSettings } from "@/components/rules/CategorisationSettings";
import { StarterRules, type StarterRule } from "@/components/rules/StarterRules";
import { AiProviderCard, type AiStatus } from "@/components/settings/AiProviderCard";
import { CategorisationForm } from "@/components/settings/CategorisationForm";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed } from "@/lib/f05-server";

import { PageHeader, SectionCard } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Categorisation settings" };

async function Settings({ newDesign = false }: { newDesign?: boolean }) {
  const [settings, starters, ai] = await Promise.all([
    serverGet<{ auto_apply_high: boolean; starter_rules_enabled: boolean }>("/categorisation/settings"),
    serverGet<{ results: StarterRule[] }>("/categorisation/starter-rules"),
    serverGet<AiStatus>("/categorisation/ai-provider"),
  ]);
  if (!settings || !starters || !ai) return <LoadFailed what="your categorisation settings" />;
  if (newDesign) {
    return (
      <div className="space-y-6">
        <CategorisationForm ai={ai} starterRulesOn={settings.starter_rules_enabled} />
        <SectionCard title="Confident matches" className="max-w-reading">
          <CategorisationSettings autoApply={settings.auto_apply_high} />
        </SectionCard>
        <section aria-label="Starter rules" className="max-w-reading space-y-2">
          <h2 className="text-base font-semibold">Starter rules</h2>
          <p className="text-sm text-fg-secondary">Each one has its own switch. They apply only while starter rules are on.</p>
          <StarterRules initial={starters.results} />
        </section>
      </div>
    );
  }
  return (
    <div className="space-y-8">
      <CategorisationSettings autoApply={settings.auto_apply_high} />
      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Starter rules</h2>
        <StarterRules initial={starters.results} />
      </section>
      <AiProviderCard initial={ai} />
    </div>
  );
}

export default async function CategorisationSettingsPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Categorisation" description="Starter rules and suggestions." />
        <Suspense fallback={<Skeleton label="Loading your settings" />}>
          <Settings newDesign />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Categorisation</h1>
      <Suspense fallback={<Skeleton label="Loading your settings" />}>
        <Settings />
      </Suspense>
    </div>
  );
}
