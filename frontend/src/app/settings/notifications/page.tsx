import type { Metadata } from "next";
import { Suspense } from "react";

import { ChannelSettings } from "@/components/obligations/ChannelSettings";
import { Alert } from "@/components/ui/Alert";
import { KeyValue, LinkButton, PageHeader, ProtoCard } from "@/components/ui/Page";
import { FormCard } from "@/components/settings/FormCard";
import { assetsGet } from "@/lib/assetsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { NotificationSettings } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Reminders" };

async function SettingsLoader() {
  const settings = await obligationsGet<NotificationSettings>("/me/notification-settings");
  if (!settings) {
    return (
      <Alert tone="danger" title="Couldn't load your reminder settings">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  return <ChannelSettings settings={settings} />;
}

async function LeadTimes() {
  const a = await assetsGet<{ warranty_lead_days: number; amc_lead_days: number; expiry_lead_days: number }>("/asset-settings");
  if (!a) return <p className="text-fg-secondary">Not available to you. Only the household owner sees these.</p>;
  return (
    <KeyValue
      rows={[
        ["Warranty ends", `${a.warranty_lead_days} days before`],
        ["Service plan ends", `${a.amc_lead_days} days before`],
        ["Insurance and certificates", `${a.expiry_lead_days} days before`],
      ]}
    />
  );
}

export default async function NotificationSettingsPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Reminders" />
        <Suspense fallback={<Skeleton label="Loading your reminder settings" rows={4} />}>
          <FormCard>
            <SettingsLoader />
          </FormCard>
        </Suspense>
        <ProtoCard title="How early to remind you">
          <Suspense fallback={<Skeleton label="Loading lead times" rows={2} />}>
            <LeadTimes />
          </Suspense>
        </ProtoCard>
        <ProtoCard
          title="Coming up in the next four months"
          actions={
            <>
              <LinkButton href="/upcoming">Bills to pay</LinkButton>
              <LinkButton href="/warranties">Warranties</LinkButton>
            </>
          }
        >
          <p className="text-fg-secondary">A single list of what will remind you, and when, is not available yet. Bills and warranties each show their own dates.</p>
        </ProtoCard>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Reminders</h1>
      <p className="max-w-reading text-fg-secondary">
        Choose where reminders reach you. Messages outside the app stay short and leave out account numbers.
      </p>
      <Suspense fallback={<Skeleton label="Loading your reminder settings" rows={4} />}>
        <SettingsLoader />
      </Suspense>
    </div>
  );
}
