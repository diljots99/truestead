import Decimal from "decimal.js";
import Link from "next/link";
import type { ReactNode } from "react";

import { ShareBar } from "@/components/charts/Bars";
import { MoneyInOutChart, NetWorthChart } from "@/components/charts/NetWorthCharts";
import { Money } from "@/components/Money";
import { type CategoryLine, categoryLines, rupees, share, total } from "@/components/reports/categoryMath";
import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { DateRangeForm } from "@/components/reports/HistoryScreen";
import { PrintButton } from "@/components/reports/PrintButton";
import { ActionList, type ActionRow, LinkButton, NotAvailableYet, PageHeader, ProtoCard, ProtoTable, StatGrid, SubTabs } from "@/components/ui/Page";
import { type CashFlowSeries, type Dashboard, type Explanation, type History, type Line, dateWords } from "@/lib/networth";
import { PERIODS, type Period } from "@/lib/reportPeriods";

export interface PropertyResult {
  id: string;
  name: string;
  /** Null when the figures for this property could not be read. */
  pnl: { rental_income: string; expenses: Record<string, string>; loan_interest: string; after_interest: string } | null;
}

const lines = (list: Line[]) =>
  list.map((l) => [l.label, l.item_count === 1 ? "1 item" : `${l.item_count} items`, <Money key={l.key} value={l.amount} />]);

function CategoryTable({ caption, heading, list }: { caption: string; heading: string; list: CategoryLine[] }) {
  const whole = total(list);
  const compared = list.some((l) => l.previous !== null);
  const change = (now: Decimal, before: Decimal) =>
    now.equals(before) ? "No change" : <Money value={rupees(now.minus(before))} flow={now.gt(before) ? "in" : undefined} />;
  const before = list.reduce((t, l) => t.plus(l.previous ?? 0), new Decimal(0));
  return (
    <ProtoTable
      caption={caption}
      columns={[
        { h: heading },
        { h: "Amount", num: true },
        { h: "Share" },
        ...(compared ? [{ h: "Previous period", num: true }, { h: "Change", num: true }] : []),
      ]}
      empty="Nothing recorded in this period."
      rows={[
        ...list.map((l) => [
          l.name,
          <Money key="a" value={rupees(l.amount)} />,
          <ShareBar key="s" percent={share(l.amount, whole)} />,
          ...(compared ? [<Money key="p" value={rupees(l.previous ?? new Decimal(0))} />, change(l.amount, l.previous ?? new Decimal(0))] : []),
        ]),
        ...(list.length > 0
          ? [
              [
                <b key="t">Total</b>,
                <Money key="a" value={rupees(whole)} />,
                "",
                ...(compared ? [<Money key="p" value={rupees(before)} />, change(whole, before)] : []),
              ],
            ]
          : []),
      ]}
    />
  );
}

/** The prototype's one-page Full picture: period, four figures, two charts, what you own and owe,
 * money in and out by category, property results and the checks. */
export function FullPictureScreen({
  data,
  period,
  today,
  controls,
  history,
  flow,
  explanation,
  categories,
  previous,
  properties,
}: {
  data: Dashboard;
  period: Period;
  today: string;
  controls: ReactNode;
  history: History | null;
  flow: CashFlowSeries | null;
  explanation: Explanation | null;
  /** Null when category totals could not be read (only the household owner may). */
  categories: CategoryTotalRow[] | null;
  previous: CategoryTotalRow[] | null;
  properties: PropertyResult[] | null;
}) {
  const sheet = data.balance_sheet;
  const income = categories ? categoryLines(categories, "income", previous) : [];
  const spending = categories ? categoryLines(categories, "expense", previous) : [];
  const earned = total(income);
  const spent = total(spending);
  const uncategorised = categories?.some((r) => r.name === "Uncategorised" && !new Decimal(r.total.amount).isZero()) ?? false;

  const checks: ActionRow[] = [];
  if (sheet.unknown_items.length > 0) {
    checks.push({ id: "u", text: `No current value, so not counted: ${sheet.unknown_items.map((i) => i.label).join(", ")}.`, action: "Add values", href: "/net-worth" });
  }
  if (uncategorised) checks.push({ id: "c", text: "Some transactions in this period have no category.", action: "Review", href: "/review" });

  return (
    <div className="space-y-4">
      <PageHeader
        title="Full picture"
        description={`Assets (what you own), liabilities (what you owe), income (money in) and expenses (money out), on one page. Balances are as of ${dateWords(data.as_of)}. Income and expenses are from ${dateWords(period.from)} to ${dateWords(period.to)}.`}
        actions={
          <div className="flex flex-wrap gap-2 print:hidden">
            <PrintButton />
            <LinkButton href="/reports">Open report builder</LinkButton>
          </div>
        }
      />
      <div className="space-y-3 print:hidden">
        {controls}
        <SubTabs
          label="Report period"
          current={period.key}
          tabs={PERIODS.map((p) => ({ id: p.id, label: p.label, href: `/full-picture?period=${p.id}` }))}
        />
        {period.key === "custom" ? (
          <DateRangeForm path="/full-picture" from={period.from} to={period.to} today={today} hidden={{ period: "custom" }} />
        ) : null}
      </div>
      <StatGrid
        items={[
          { title: "Net worth (equity: assets − liabilities)", value: <Money value={sheet.net_worth} />, note: sheet.complete ? "Complete" : `Incomplete: ${sheet.unknown_items.length} values unknown`, href: "/net-worth/history" },
          { title: "Owned (total assets)", value: <Money value={sheet.assets_total} />, note: "Cash, investments, property, vehicles, appliances", href: "/net-worth" },
          { title: "Owed (total liabilities)", value: <Money value={sheet.liabilities_total} />, note: "Loans, cards, tenant deposits", href: "/loans" },
          {
            title: `Left over (net income), ${period.label.toLowerCase()}`,
            value: categories ? <Money value={rupees(earned.minus(spent))} flow={earned.gt(spent) ? "in" : "none"} /> : "Unknown",
            note: categories ? "Income less expenses" : "Category totals could not be read",
          },
          ...(explanation
            ? [{ title: "Net worth change", value: <Money value={explanation.change} flow={explanation.change.amount.startsWith("-") ? "none" : "in"} />, note: <>From <Money value={explanation.opening_net_worth} /> on {dateWords(explanation.period_start)}</> }]
            : []),
        ]}
      />
      <NetWorthChart history={history} note="One point for each month; a short period is charted over six months." />
      <MoneyInOutChart flow={flow} />
      <div className="grid gap-3 lg:grid-cols-2">
        <ProtoCard title="What you own (assets)">
          <ProtoTable caption="Assets" columns={[{ h: "Item" }, { h: "Kind" }, { h: "Value", num: true }]} rows={[...lines(sheet.asset_lines), [<b key="t">Total assets</b>, "", <Money key="v" value={sheet.assets_total} />]]} />
        </ProtoCard>
        <ProtoCard title="What you owe (liabilities)">
          <ProtoTable caption="Liabilities" columns={[{ h: "Item" }, { h: "Kind" }, { h: "Amount", num: true }]} rows={[...lines(sheet.liability_lines), [<b key="t">Total liabilities</b>, "", <Money key="v" value={sheet.liabilities_total} />]]} />
        </ProtoCard>
      </div>
      {categories ? (
        <>
          <p className="text-sm text-fg-secondary">
            Money in and out below covers the whole household.
            {period.previous ? ` Previous period: ${dateWords(period.previous.from)} to ${dateWords(period.previous.to)}.` : ""}
          </p>
          <ProtoCard title="Money in (income)">
            <CategoryTable caption={`Income, ${period.label.toLowerCase()}`} heading="Where from" list={income} />
          </ProtoCard>
          <ProtoCard title="Money out (expenses)">
            <CategoryTable caption={`Expenses, ${period.label.toLowerCase()}`} heading="What for" list={spending} />
            <p className="text-sm text-fg-secondary">
              See <Link className="text-fg-link underline" href="/reports/categories">Reports by category</Link>.
            </p>
          </ProtoCard>
        </>
      ) : (
        <NotAvailableYet>Money in and out by category could not be read. Only the household owner can see it.</NotAvailableYet>
      )}
      <ProtoCard title="By property">
        {properties === null ? (
          <p className="text-fg-secondary">The properties could not be read.</p>
        ) : (
          <ProtoTable
            caption="Each property in this period"
            columns={[{ h: "Property" }, { h: "Rent received", num: true }, { h: "Costs", num: true }, { h: "Loan interest", num: true }, { h: "Net", num: true }]}
            empty="No property to report."
            rows={properties.map((p) => {
              const x = p.pnl;
              const link = (
                <Link key="n" className="text-fg-link underline" href={`/properties/${p.id}`}>
                  {p.name}
                </Link>
              );
              if (!x) return [link, "Unknown", "Unknown", "Unknown", "Unknown"];
              const costs = Object.values(x.expenses).reduce((t, v) => t.plus(v), new Decimal(0));
              return [
                link,
                <Money key="r" value={rupees(new Decimal(x.rental_income))} />,
                <Money key="c" value={rupees(costs)} />,
                <Money key="i" value={rupees(new Decimal(x.loan_interest))} />,
                <Money key="a" value={rupees(new Decimal(x.after_interest))} />,
              ];
            })}
          />
        )}
      </ProtoCard>
      <ProtoCard title="Checks and what is left out">
        <p className="text-sm text-fg-secondary">
          Assets <Money value={sheet.assets_total} /> less liabilities <Money value={sheet.liabilities_total} /> equals net worth <Money value={sheet.net_worth} />. Loan principal repaid and transfers between your own accounts are not expenses.
        </p>
        <ActionList rows={checks} emptyText="Nothing left out" />
      </ProtoCard>
      <NotAvailableYet>
        Saving this report and sharing it by link are not stored yet. Use Print or save as PDF for a copy, or the report builder under Records to export figures.
      </NotAvailableYet>
    </div>
  );
}
