import type { Metadata } from "next";
import { Suspense } from "react";

import { MatchingSettingsForm } from "@/components/accounts/MatchingSettingsForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Transfer matching" };

async function SettingsLoader() {
  const api = await serverApi();
  const [settings, people] = await Promise.all([api.GET("/settings/accounts"), api.GET("/people")]);
  if (!settings.data) {
    return (
      <Alert tone="danger" title="Couldn't load the settings">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  return <MatchingSettingsForm settings={settings.data} canEdit={Boolean(people.data)} />;
}

export default function MatchingSettingsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Transfer matching</h1>
      <p className="max-w-reading text-fg-secondary">
        How closely two entries must agree before we suggest they are one transfer between your accounts.
      </p>
      <Suspense fallback={<Skeleton label="Loading the settings" rows={4} />}>
        <SettingsLoader />
      </Suspense>
    </div>
  );
}
