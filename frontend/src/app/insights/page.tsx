import type { Metadata } from "next";
import { Suspense } from "react";

import { InsightsReport } from "@/components/insights/InsightsReport";
import { categoryLines, total } from "@/components/reports/categoryMath";
import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { RecurringProposals, type RecurringProposalView } from "@/components/insights/RecurringProposals";
import { type InsightSettingsView, SpendingAlerts, type SpendingAlertView } from "@/components/insights/SpendingAlerts";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { serverApi, serverGet } from "@/lib/bff";
import { LoadFailed } from "@/lib/f05-server";
import { type MonthSpend, payments } from "@/lib/insights";
import type { Dashboard } from "@/lib/networth";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { monthEnd, monthsIn, monthTick, periodFor } from "@/lib/reportPeriods";
import { requestToday } from "@/lib/today";
import { toTransactionRow, type TransactionRow } from "@/lib/transactions";

export const metadata: Metadata = { title: "Insights" };

async function Insights() {
  const [recurring, alerts, settings] = await Promise.all([
    serverGet<{ results: RecurringProposalView[] }>("/recurring-proposals"),
    serverGet<{ results: SpendingAlertView[] }>("/spending-alerts"),
    serverGet<InsightSettingsView>("/insights/settings"),
  ]);
  if (!recurring || !alerts || !settings) return <LoadFailed what="your insights" />;
  return (
    <Tabs
      label="Insights"
      tabs={[
        { id: "recurring", label: "Recurring", count: recurring.results.length },
        { id: "unusual", label: "Unusual spending", count: alerts.results.length },
      ]}
      panels={{
        recurring: <RecurringProposals initial={recurring.results} />,
        unusual: <SpendingAlerts initial={alerts.results} settings={settings} />,
      }}
    />
  );
}

/** Month charts and the payee lists read one request per month and 200 transactions per page. */
const MAX_MONTHS = 24;
const MAX_ENTRY_PAGES = 10;

const totals = (from: string, to: string) => serverGet<CategoryTotalRow[]>(`/reports/category-totals?from=${from}&to=${to}`);

async function periodRows(from: string, to: string): Promise<{ rows: TransactionRow[]; cut: boolean } | null> {
  const api = await serverApi();
  const rows: TransactionRow[] = [];
  let cursor: string | undefined;
  for (let page = 0; page < MAX_ENTRY_PAGES; page += 1) {
    const { data } = await api.GET("/entries", { params: { query: { from, to, page_size: 200, cursor } } });
    if (!data) return null;
    rows.push(...(data.results ?? []).map(toTransactionRow));
    cursor = data.next ?? undefined;
    if (!cursor) break;
  }
  return { rows, cut: !!cursor };
}

async function monthly(from: string, to: string): Promise<MonthSpend[]> {
  const read = await Promise.all(
    monthsIn(from, to)
      .slice(-MAX_MONTHS)
      .map(async (month) => {
        const first = `${month}-01`;
        const rows = await totals(first < from ? from : first, monthEnd(first) > to ? to : monthEnd(first));
        const spending = categoryLines(rows ?? [], "expense", null);
        return {
          label: monthTick(month),
          spent: total(spending),
          earned: total(categoryLines(rows ?? [], "income", null)),
          byCategory: Object.fromEntries(spending.map((l) => [l.name, l.amount])),
        };
      }),
  );
  // Months before the first record would drag the average down, so they are left off.
  const start = read.findIndex((m) => !m.spent.isZero() || !m.earned.isZero());
  return start < 0 ? [] : read.slice(start);
}

/** New design: the prototype's report, with what was already found in the records under it. */
async function Report({ searchParams }: { searchParams: Search }) {
  const q = await searchParams;
  const today = await requestToday();
  const period = periodFor(today, q.period, q.from, q.to);
  const [rows, previous, months, entries, dashboard] = await Promise.all([
    totals(period.from, period.to),
    period.previous ? totals(period.previous.from, period.previous.to) : null,
    monthly(period.from, period.to),
    periodRows(period.from, period.to),
    serverGet<Dashboard>("/dashboard"),
  ]);
  if (!rows || !entries) return <LoadFailed what="your insights" />;
  return (
    <InsightsReport
      period={period}
      today={today}
      income={categoryLines(rows, "income", previous)}
      spending={categoryLines(rows, "expense", previous)}
      months={months}
      rows={payments(entries.rows)}
      cut={entries.cut}
      liquidity={dashboard?.liquidity ?? null}
    >
      <section aria-label="Also found in your records" className="space-y-3">
        <h2 className="text-base font-semibold">Also found in your records</h2>
        <Insights />
      </section>
    </InsightsReport>
  );
}

type Search = Promise<Record<string, string | undefined>>;

export default async function InsightsPage({ searchParams }: { searchParams: Search }) {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading your insights" rows={6} />}>
        <Report searchParams={searchParams} />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Insights</h1>
      <Suspense fallback={<Skeleton label="Loading your insights" />}>
        <Insights />
      </Suspense>
    </div>
  );
}
