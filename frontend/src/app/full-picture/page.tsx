import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { ActionList, type ActionRow, LinkButton, NotAvailableYet, PageHeader, ProtoCard, ProtoTable, StatGrid } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { type Dashboard, dateWords, type Line } from "@/lib/networth";
import { chosenFrom, dashboardGet, type SearchParams } from "@/lib/networthApi";

export const metadata: Metadata = { title: "Full picture" };

const rows = (lines: Line[]) =>
  lines.map((l) => [l.label, l.item_count === 1 ? "1 item" : `${l.item_count} items`, <Money key={l.key} value={l.amount} />]);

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

export default function FullPicturePage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the full picture" rows={6} />}>
      <View searchParams={searchParams} />
    </Suspense>
  );
}
