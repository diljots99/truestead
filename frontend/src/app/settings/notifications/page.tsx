import type { Metadata } from "next";
import { Suspense } from "react";

import { ChannelSettings } from "@/components/obligations/ChannelSettings";
import { Alert } from "@/components/ui/Alert";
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

export default function NotificationSettingsPage() {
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
