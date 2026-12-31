import type { Metadata } from "next";
import { Suspense } from "react";

import { HealthSettingsScreen } from "@/components/home/HealthSettingsScreen";
import { SettingsForm } from "@/components/health/SettingsForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { type Score, type Settings, dateWords } from "@/lib/health";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Score settings" };

interface Versions {
  items: { version_no: number; effective_from: string; origin: string; note: string | null }[];
}

async function View() {
  const [settings, score, versions] = await Promise.all([
    serverGet<Settings>("/health-score/settings"),
    serverGet<Score>("/health-score"),
    serverGet<Versions>("/health-score/settings/versions"),
  ]);
  if (await newDesignOn()) {
    return <HealthSettingsScreen settings={settings} score={score} versions={versions?.items ?? null} />;
  }
  if (!settings || !score) {
    return (
      <Alert tone="danger" title="Couldn't load your settings">
        Try again in a moment.
      </Alert>
    );
  }
  const titles = Object.fromEntries(score.components.map((c) => [c.key, c.title]));
  return (
    <div className="space-y-6">
      <SettingsForm settings={settings} titles={titles} />
      <section aria-label="Earlier versions" className="space-y-1">
        <h2 className="font-medium">Earlier versions</h2>
        <ul className="text-sm">
          {(versions?.items ?? []).map((v) => (
            <li key={v.version_no}>
              Version {v.version_no}, from {dateWords(v.effective_from.slice(0, 10))}
              {v.note ? `: ${v.note}` : ""}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export default async function SettingsPage() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading your settings" rows={4} />}>
        <View />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Score settings</h1>
      <Suspense fallback={<Skeleton label="Loading your settings" rows={4} />}>
        <View />
      </Suspense>
    </div>
  );
}
