import type { Metadata } from "next";
import { Suspense } from "react";

import { AiReadingSettings } from "@/components/imports/AiReadingSettings";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { FormCard } from "@/components/settings/FormCard";

export const metadata: Metadata = { title: "AI reading" };

async function Settings() {
  const api = await serverApi();
  const state = await api.GET("/ai-reading");
  return (
    <AiReadingSettings
      state={(state.data as never) ?? { enabled: false, provider: "anthropic", model: "", key_set: false }}
    />
  );
}

export default async function AiReadingPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="AI reading" />
        <Suspense fallback={<Skeleton label="Loading AI reading" rows={3} />}>
          <FormCard>
            <Settings />
          </FormCard>
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">AI reading</h1>
      <Suspense fallback={<Skeleton label="Loading AI reading" rows={3} />}>
        <Settings />
      </Suspense>
    </div>
  );
}
