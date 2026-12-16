import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { FullPictureScreen, type PropertyResult } from "@/components/reports/FullPictureScreen";
import { Alert } from "@/components/ui/Alert";
import { ActionList, type ActionRow, LinkButton, NotAvailableYet, PageHeader, ProtoCard, ProtoTable, StatGrid } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { type CashFlowSeries, type Dashboard, dateWords, type Explanation, type History, type Line } from "@/lib/networth";
import { chosenFrom, Controls, dashboardGet, type SearchParams } from "@/lib/networthApi";
import type { ManagedProperty, PnlResponse } from "@/lib/properties";
import { addDays, chartFrom, periodFor } from "@/lib/reportPeriods";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Full picture" };

const rows = (lines: Line[]) =>
  lines.map((l) => [l.label, l.item_count === 1 ? "1 item" : `${l.item_count} items`, <Money key={l.key} value={l.amount} />]);

const totals = (from: string, to: string) => serverGet<CategoryTotalRow[]>(`/reports/category-totals?from=${from}&to=${to}`);

async function propertyResults(from: string, to: string): Promise<PropertyResult[] | null> {
  const page = await serverGet<{ items: ManagedProperty[] }>("/properties");
  if (!page) return null;
  return Promise.all(
    page.items.map(async (p) => ({ id: p.id, name: p.name, pnl: await serverGet<PnlResponse>(`/properties/${p.id}/pnl?from=${from}&to=${to}`) })),
  );
}

/** New design: the prototype's one-page report. */
async function ReportView({ searchParams }: { searchParams: SearchParams }) {
  const q = await searchParams;
  const one = (v: string | string[] | undefined) => (typeof v === "string" ? v : undefined);
  const today = await requestToday();
  const period = periodFor(today, one(q.period), one(q.from), one(q.to));
  const chosen = await chosenFrom(searchParams);
  const keep: Record<string, string> = { period: period.key };
  if (period.key === "custom") Object.assign(keep, { from: period.from, to: period.to });
  const start = chartFrom(period);
  const data = await dashboardGet<Dashboard>("", chosen);
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load the full picture">
        Try again in a moment. Nothing was changed.
      </Alert>
    );
  }
  const [history, flow, explanation, categories, previous, properties, controls] = await Promise.all([
    dashboardGet<History>("/history", chosen, `granularity=month&from=${start}&to=${period.to}`),
    dashboardGet<CashFlowSeries>("/cash-flow", chosen, `from=${start.slice(0, 7)}&to=${period.to.slice(0, 7)}`),
    period.key === "all"
      ? null
      : dashboardGet<Explanation>("/history/explanation", chosen, `period_start=${addDays(period.from, -1)}&period_end=${period.to}`),
    totals(period.from, period.to),
    period.previous ? totals(period.previous.from, period.previous.to) : null,
    propertyResults(period.from, period.to),
    Controls({ path: "/full-picture", chosen, keep }),
  ]);
  return (
    <FullPictureScreen
      data={data}
      period={period}
      today={today}
      controls={controls}
      history={history}
      flow={flow}
      explanation={explanation}
      categories={categories}
      previous={previous}
      properties={properties}
    />
  );
}

async function View({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const data = await dashboardGet<Dashboard>("", chosen);
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load the full picture">
        Try again in a moment. Nothing was changed.
      </Alert>
    );
  }
  const sheet = data.balance_sheet;
  const flow = data.cash_flow;
  const checks: ActionRow[] = [];
  if (sheet.unknown_items.length > 0) {
    checks.push({ id: "u", text: `No current value, so not counted: ${sheet.unknown_items.map((i) => i.label).join(", ")}.`, action: "Add values", href: "/net-worth" });
  }
  if (flow.triage_link && flow.includes_uncategorised.amount !== "0.00") {
    checks.push({ id: "c", text: "Some transactions this month have no category.", action: "Review", href: "/review" });
  }
  return (
    <div className="space-y-4">
      <PageHeader
        title="Full picture"
        description={`Assets (what you own), liabilities (what you owe), income (money in) and expenses (money out), on one page. Balances are as of ${dateWords(data.as_of)}. Income and expenses are for the month shown.`}
        actions={<LinkButton href="/reports">Open report builder</LinkButton>}
      />
      <StatGrid
        items={[
          { title: "Net worth (equity: assets − liabilities)", value: <Money value={sheet.net_worth} />, note: sheet.complete ? "Complete" : `Incomplete: ${sheet.unknown_items.length} values unknown`, href: "/net-worth/history" },
          { title: "Owned (total assets)", value: <Money value={sheet.assets_total} />, note: "Cash, investments, property, vehicles, appliances", href: "/net-worth" },
          { title: "Owed (total liabilities)", value: <Money value={sheet.liabilities_total} />, note: "Loans, cards, tenant deposits", href: "/loans" },
          { title: "Left over (net income) this month", value: <Money value={flow.net_savings} flow="in" />, note: "Income less expenses" },
        ]}
      />
      <div className="grid gap-3 lg:grid-cols-2">
        <ProtoCard title="What you own (assets)">
          <ProtoTable caption="Assets" columns={[{ h: "Item" }, { h: "Kind" }, { h: "Value", num: true }]} rows={[...rows(sheet.asset_lines), [<b key="t">Total assets</b>, "", <Money key="v" value={sheet.assets_total} />]]} />
        </ProtoCard>
        <ProtoCard title="What you owe (liabilities)">
          <ProtoTable caption="Liabilities" columns={[{ h: "Item" }, { h: "Kind" }, { h: "Amount", num: true }]} rows={[...rows(sheet.liability_lines), [<b key="t">Total liabilities</b>, "", <Money key="v" value={sheet.liabilities_total} />]]} />
        </ProtoCard>
      </div>
      <div className="grid gap-3 lg:grid-cols-2">
        <ProtoCard title="Money in (income)">
          <ProtoTable caption="Income this month" columns={[{ h: "Where from" }, { h: "Amount", num: true }]} rows={[["Take-home pay and other income", <Money key="a" value={flow.income_take_home} />], [<b key="t">Total income</b>, <Money key="b" value={flow.income} />]]} />
        </ProtoCard>
        <ProtoCard title="Money out (expenses)">
          <ProtoTable caption="Expenses this month" columns={[{ h: "What for" }, { h: "Amount", num: true }]} rows={[["Everything spent", <Money key="a" value={flow.expenses} />], [<b key="t">Total expenses</b>, <Money key="b" value={flow.expenses} />]]} />
          <p className="text-sm text-fg-secondary">
            By category, see <Link className="text-fg-link underline" href="/reports/categories">Reports by category</Link>.
          </p>
        </ProtoCard>
      </div>
      <ProtoCard title="Checks and what is left out">
        <p className="text-sm text-fg-secondary">
          Assets <Money value={sheet.assets_total} /> less liabilities <Money value={sheet.liabilities_total} /> equals net worth <Money value={sheet.net_worth} />. Loan principal repaid and transfers between your own accounts are not expenses.
        </p>
        <ActionList rows={checks} emptyText="Nothing left out" />
      </ProtoCard>
      <NotAvailableYet>Saving this report, exporting it and sharing it by link are not available yet. Use the report builder under Records to export figures.</NotAvailableYet>
    </div>
  );
}

export default async function FullPicturePage({ searchParams }: { searchParams: SearchParams }) {
  const Screen = (await newDesignOn()) ? ReportView : View;
  return (
    <Suspense fallback={<Skeleton label="Loading the full picture" rows={6} />}>
      <Screen searchParams={searchParams} />
    </Suspense>
  );
}
