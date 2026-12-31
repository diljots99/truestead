import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { RemindersPage } from "@/app/alerts/RemindersPage";
import { AlertsList, type BudgetAlertView } from "@/components/alerts/AlertsList";
import { ReminderRuleForm } from "@/components/obligations/ReminderRuleForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { LoadFailed } from "@/lib/f05-server";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import type { NotificationItem } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Alerts" };

async function Reminders() {
  const data = await obligationsGet<{ items: NotificationItem[] }>("/me/alerts");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your reminders">
        Try again in a moment.
      </Alert>
    );
  }
  if (data.items.length === 0) return <p className="text-fg-secondary">No reminders.</p>;
  return (
    <ul className="max-w-reading divide-y divide-line-input">
      {data.items.map((n) => (
        <li key={n.id} className="py-3">
          <Link href={n.deep_link} className="underline">
            {n.title}
          </Link>
          <p className="text-sm text-fg-secondary">{n.body}</p>
        </li>
      ))}
    </ul>
  );
}

async function BudgetAlerts() {
  const list = await serverGet<{ results: BudgetAlertView[] }>("/budget-alerts");
  if (!list) return <LoadFailed what="your budget alerts" />;
  return <AlertsList initial={list.results} />;
}

export default async function AlertsPage() {
  if (await newDesignOn()) {
    return (
      <RemindersPage>
        <Suspense fallback={<Skeleton label="Loading your reminders" rows={3} />}>
          <Reminders />
        </Suspense>
        <Suspense fallback={<Skeleton label="Loading your budget alerts" />}>
          <BudgetAlerts />
        </Suspense>
      </RemindersPage>
    );
  }
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Alerts</h1>
      <section className="space-y-2">
        <h2 className="text-xl font-semibold">Reminders</h2>
        <Link href="/alerts/history" className="text-sm underline">
          What was sent
        </Link>
        <Suspense fallback={<Skeleton label="Loading your reminders" rows={3} />}>
          <Reminders />
        </Suspense>
        <ReminderRuleForm />
      </section>
      <section className="space-y-2">
        <h2 className="text-xl font-semibold">Budget alerts</h2>
        <p className="max-w-reading text-fg-secondary">Unusual-spending alerts are under Insights.</p>
        <Suspense fallback={<Skeleton label="Loading your budget alerts" />}>
          <BudgetAlerts />
        </Suspense>
      </section>
    </div>
  );
}
