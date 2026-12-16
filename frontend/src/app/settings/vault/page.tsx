import type { Metadata } from "next";
import { Suspense } from "react";

import { VaultSettings } from "@/components/documents/VaultSettings";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Document vault settings" };

async function Settings() {
  const api = await serverApi();
  const [health, saved] = await Promise.all([api.GET("/document-vault/health"), api.GET("/file-passwords")]);
  if (!health.data && !saved.data) {
    return (
      <Alert tone="info" title="Only the household owner can see the vault settings" />
    );
  }
  return <VaultSettings health={health.data ?? null} saved={saved.data ?? []} />;
}

export default async function VaultSettingsPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Document vault" />
        <Suspense fallback={<Skeleton label="Loading the vault settings" rows={4} />}>
          <Settings />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Document vault</h1>
      <Suspense fallback={<Skeleton label="Loading the vault settings" rows={4} />}>
        <Settings />
      </Suspense>
    </div>
  );
}
