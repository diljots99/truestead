import { Suspense, type ReactNode } from "react";

import { BillsHeader } from "@/components/bills/BillsHeader";
import { ReminderSettings, SentTable, type BudgetWarn } from "@/components/bills/RemindersScreen";
import { Alert } from "@/components/ui/Alert";
import { SectionCard } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { ChannelSetting, DeliveryRow } from "@/lib/obligations";
import { householdPeople, obligationsGet, obligationsGetAll } from "@/lib/obligationsApi";

async function Body() {
  const [sent, rules, settings, budgets] = await Promise.all([
    obligationsGetAll<DeliveryRow>("/me/delivery-history"),
    obligationsGet<{ scope: string; offsets_before: number[]; overdue_offsets_after: number[] }[]>("/reminder-rules"),
    obligationsGet<{ channels: ChannelSetting[] }>("/me/notification-settings"),
    serverGet<{ results: (BudgetWarn & { period_start: string })[] }>("/budgets"),
  ]);
  const rule = rules?.find((r) => r.scope === "household");
  const latest = budgets?.results.map((b) => b.period_start).sort().at(-1);
  return (
    <div className="space-y-4">
      {sent ? (
        <SentTable rows={sent} />
      ) : (
        <Alert tone="danger" title="Couldn't load what was sent">
          Try again in a moment.
        </Alert>
      )}
      {rule && settings && budgets ? (
        <ReminderSettings
          before={rule.offsets_before}
          after={rule.overdue_offsets_after}
          budgets={budgets.results.filter((b) => b.period_start === latest)}
          email={settings.channels.some((c) => c.channel === "email" && c.enabled)}
        />
      ) : (
        <Alert tone="danger" title="Couldn't load your reminder settings">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}

/** The prototype's "Alerts and reminders": what was sent, then when to remind. */
export async function RemindersPage({ children }: { children?: ReactNode }) {
  return (
    <div className="space-y-4">
      <BillsHeader title="Alerts and reminders" people={await householdPeople()} />
      <Suspense fallback={<Skeleton label="Loading your reminders" rows={4} />}>
        <Body />
      </Suspense>
      {children ? <SectionCard title="Waiting for you">{children}</SectionCard> : null}
    </div>
  );
}
