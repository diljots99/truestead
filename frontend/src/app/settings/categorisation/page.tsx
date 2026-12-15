import type { Metadata } from "next";
import { Suspense } from "react";

import { CategorisationSettings } from "@/components/rules/CategorisationSettings";
import { StarterRules, type StarterRule } from "@/components/rules/StarterRules";
import { AiProviderCard, type AiStatus } from "@/components/settings/AiProviderCard";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed } from "@/lib/f05-server";

import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { FormCard } from "@/components/ui/ProtoSettings";

export const metadata: Metadata = { title: "Categorisation settings" };

async function Settings() {
  const [settings, starters, ai] = await Promise.all([
    serverGet<{ auto_apply_high: boolean }>("/categorisation/settings"),
    serverGet<{ results: StarterRule[] }>("/categorisation/starter-rules"),
    serverGet<AiStatus>("/categorisation/ai-provider"),
  ]);
  if (!settings || !starters || !ai) return <LoadFailed what="your categorisation settings" />;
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
        <PageHeader title="Categorisation" />
        <Suspense fallback={<Skeleton label="Loading your settings" />}>
          <Settings />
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
