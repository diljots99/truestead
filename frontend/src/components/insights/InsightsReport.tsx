import Decimal from "decimal.js";
import Link from "next/link";
import type { ReactNode } from "react";

import { ColumnChart, HBars, ShareBar, SplitBar } from "@/components/charts/Bars";
import { ChartKey, Numbers } from "@/components/charts/Parts";
import { WhatIf } from "@/components/insights/WhatIf";
import { Money } from "@/components/Money";
import { type CategoryLine, rupees, share, total } from "@/components/reports/categoryMath";
import { DateRangeForm } from "@/components/reports/HistoryScreen";
import { PageHeader, ProtoCard, ProtoTable, StatGrid, StatusChip, SubTabs } from "@/components/ui/Page";
import { formatMoney } from "@/lib/format/money";
import { type MonthSpend, type Payment, biggest, findings, isFixed, payees, percentChange, stacked, unusual } from "@/lib/insights";
import { type Dashboard, dateWords } from "@/lib/networth";
import { PERIODS, type Period } from "@/lib/reportPeriods";

const words = (d: Decimal) => formatMoney(rupees(d)).text;

const LEVELS = {
  warn: ["warning", "Look at this"],
  ok: ["success", "Good news"],
  info: ["neutral", "Worth knowing"],
} as const;

/** The prototype's Insights page: where the money goes, what changed, what to look at, what if. */
export function InsightsReport({
  period,
  today,
  income,
  spending,
  months,
  rows,
  cut,
  liquidity,
  children,
}: {
  period: Period;
  today: string;
  income: CategoryLine[];
  spending: CategoryLine[];
  months: MonthSpend[];
  /** Money paid out in the period. */
  rows: Payment[];
  /** True when there were more transactions than the page reads. */
  cut: boolean;
  /** Null when the dashboard could not be read. */
  liquidity: Dashboard["liquidity"] | null;
  /** What else was found in your records (recurring payments, unusual spending alerts). */
  children?: ReactNode;
}) {
  const spent = total(spending);
  const earned = total(income);
  const left = earned.minus(spent);
  const before = spending.some((l) => l.previous !== null) ? spending.reduce((t, l) => t.plus(l.previous ?? 0), new Decimal(0)) : null;
  const active = Math.max(1, months.length);
  const average = spent.div(active);
  const cash = liquidity ? new Decimal(liquidity.immediately_available.amount) : null;
  const overdue = (liquidity?.dues ?? [])
    .filter((d) => d.due_date < today && d.amount)
    .reduce((t, d) => t.plus(d.amount!.amount), new Decimal(0));
  const found = findings({
    spending,
    earned,
    months,
    cash,
    average,
    large: unusual(rows),
    uncategorised: spending.some((l) => l.name === "Uncategorised"),
    overdue,
    from: period.from,
    to: period.to,
  });
  const fixed = total(spending.filter((l) => isFixed(l.name)));
  const series = stacked(spending, months);
  const after = liquidity ? new Decimal(liquidity.available_after_dues.amount) : null;
  const drill = (l: CategoryLine) => `/transactions?category=${l.id}&from=${period.from}&to=${period.to}`;
  return (
    <div className="space-y-4">
      <PageHeader
        title="Insights"
        description={`${dateWords(period.from)} to ${dateWords(period.to)}${period.previous ? `, compared with ${dateWords(period.previous.from)} to ${dateWords(period.previous.to)}` : ""}. The whole household; loan principal and transfers between your own accounts are not counted as spending.`}
      />
      <SubTabs label="Report period" current={period.key} tabs={PERIODS.map((p) => ({ id: p.id, label: p.label, href: `/insights?period=${p.id}` }))} />
      {period.key === "custom" ? <DateRangeForm path="/insights" from={period.from} to={period.to} today={today} hidden={{ period: "custom" }} /> : null}
      <StatGrid
        items={[
          { title: "Spent (expenses)", value: <Money value={rupees(spent)} />, note: before ? `${percentChange(spent, before)} vs previous period` : undefined },
          { title: "Came in (income)", value: <Money value={rupees(earned)} /> },
          { title: "Left over (net income)", value: <Money value={rupees(left)} flow="in" />, note: earned.gt(0) ? `${share(left, earned)}% of income kept` : undefined },
          { title: "Average spend a month", value: <Money value={rupees(average)} />, note: `Over ${active} ${active === 1 ? "month" : "months"} of records` },
          { title: "Cash covers", value: cash && average.gt(0) ? `${cash.div(average).toFixed(1)} months` : "Unknown", note: "At the current pace" },
        ]}
      />
      <ProtoCard title="Things worth a look">
        {found.length === 0 ? (
          <p>Nothing stands out in this period.</p>
        ) : (
          <ul className="divide-y divide-line-subtle">
            {found.map((f) => (
              <li key={f.text} className="flex flex-wrap items-center gap-3 py-2">
                <StatusChip tone={LEVELS[f.level][0]}>{LEVELS[f.level][1]}</StatusChip>
                <span className="min-w-0 flex-1">{f.text}</span>
                {f.action ? (
                  <Link href={f.action.href} className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken">
                    {f.action.label}
                  </Link>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </ProtoCard>
      <ProtoCard title="Where the money goes (expenses by category)">
        {spending.length === 0 ? (
          <p>No spending recorded in this period.</p>
        ) : (
          <>
            <HBars label="Spending by category" rows={spending.slice(0, 10).map((l) => ({ name: l.name, value: l.amount.toNumber(), text: words(l.amount) }))} />
            {spending.length > 10 ? <p className="text-sm text-fg-secondary">The {spending.length - 10} smaller categories are in the table.</p> : null}
            <ProtoTable
              caption="Every category, biggest first"
              columns={[{ h: "Category" }, { h: "Amount", num: true }, { h: "Share" }, { h: "Previous", num: true }, { h: "Change", num: true }, { h: "Action" }]}
              rows={spending.map((l) => [
                <span key="n">
                  {l.name}
                  {isFixed(l.name) ? <span className="text-fg-secondary"> (fixed)</span> : null}
                </span>,
                <Money key="a" value={rupees(l.amount)} />,
                <ShareBar key="s" percent={share(l.amount, spent)} />,
                l.previous === null ? "Not compared" : <Money key="p" value={rupees(l.previous)} />,
                l.previous === null ? "Not compared" : percentChange(l.amount, l.previous),
                <Link key="d" className="text-fg-link underline" href={drill(l)}>
                  See them<span className="sr-only"> in {l.name}</span>
                </Link>,
              ])}
            />
          </>
        )}
      </ProtoCard>
      <ProtoCard title="Month by month, by category">
        {spent.isZero() ? (
          <p>No spending recorded in this period.</p>
        ) : (
          <>
            <ColumnChart
              stacked
              label="Spending by category over time"
              summary={`Spending by category for each month. ${months.map((m) => `${m.label} ${words(m.spent)}`).join("; ")}`}
              periods={months.map((m) => m.label)}
              series={series.map((s) => ({ name: s.name, values: s.values.map((v) => v.toNumber()) }))}
            />
            <ChartKey items={series.map((s) => s.name)} />
            <Numbers>
              <ProtoTable
                caption="Spending by category, month by month"
                columns={[{ h: "Month" }, ...series.map((s) => ({ h: s.name, num: true })), { h: "Total", num: true }]}
                rows={months.map((m, i) => [m.label, ...series.map((s) => <Money key={s.name} value={rupees(s.values[i])} />), <Money key="t" value={rupees(m.spent)} />])}
              />
            </Numbers>
          </>
        )}
      </ProtoCard>
      <ProtoCard title="Fixed or flexible">
        {spent.gt(0) ? (
          <>
            <SplitBar
              label="Fixed or flexible spending"
              parts={[
                { name: "Fixed", value: fixed.toNumber(), text: words(fixed) },
                { name: "Flexible", value: spent.minus(fixed).toNumber(), text: words(spent.minus(fixed)) },
              ]}
            />
            <p className="text-sm text-fg-secondary">
              Fixed means bills that come whether or not you choose them: utilities, rent, loan interest, insurance, subscriptions and education. This is a simple rule, not your own labels.
            </p>
          </>
        ) : (
          <p>Nothing to show.</p>
        )}
      </ProtoCard>
      <ProtoCard title="Where the money comes from (income)">
        {income.length === 0 ? (
          <p>No income recorded in this period.</p>
        ) : (
          <HBars label="Income by source" rows={income.slice(0, 8).map((l) => ({ name: l.name, value: l.amount.toNumber(), text: words(l.amount) }))} />
        )}
      </ProtoCard>
      <ProtoCard title="Who and what you paid most">
        {cut ? <p className="text-sm text-fg-secondary">There are more transactions than this page reads, so the two lists below cover the newest ones only.</p> : null}
        <ProtoTable
          caption="Biggest payees in this period"
          columns={[{ h: "Paid to" }, { h: "Total", num: true }, { h: "Payments", num: true }]}
          empty="Nothing to show."
          rows={payees(rows).map((p) => [p.name, <Money key="a" value={rupees(p.amount)} />, p.count])}
        />
      </ProtoCard>
      <ProtoCard title="Biggest single payments (to investigate)">
        <ProtoTable
          caption="The eight largest payments in this period"
          columns={[{ h: "Date" }, { h: "What" }, { h: "Category" }, { h: "Amount", num: true }, { h: "Action" }]}
          empty="Nothing to show."
          rows={biggest(rows).map((p) => [
            p.date ? dateWords(p.date) : "Not dated",
            p.description,
            p.category,
            <Money key="a" value={rupees(p.amount)} />,
            <Link key="o" className="text-fg-link underline" href={`/entries/${p.id}`}>
              Open<span className="sr-only"> {p.description}</span>
            </Link>,
          ])}
        />
      </ProtoCard>
      <ProtoCard title="Cash and what is already committed">
        {liquidity && cash && after ? (
          <>
            <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[max-content_1fr]">
              <dt className="text-fg-secondary">Cash you can use now</dt>
              <dd>
                <Money value={liquidity.immediately_available} />
              </dd>
              <dt className="text-fg-secondary">Due in the next {liquidity.dues_window_days} days</dt>
              <dd>
                <Money value={liquidity.dues_total} />
              </dd>
              <dt className="text-fg-secondary">Left after those</dt>
              <dd className="flex flex-wrap items-center gap-2">
                <Money value={liquidity.available_after_dues} />
                <StatusChip tone={after.lt(0) ? "danger" : after.lt(average) ? "warning" : "success"}>
                  {after.lt(0) ? "Short" : after.lt(average) ? "Tight" : "Comfortable"}
                </StatusChip>
              </dd>
            </dl>
            <p className="text-sm text-fg-secondary">
              An emergency fund of 6 months of spending would be <Money value={rupees(average.times(6))} />. You can use <Money value={liquidity.immediately_available} /> now.
            </p>
          </>
        ) : (
          <p className="text-fg-secondary">Cash and dues could not be read.</p>
        )}
      </ProtoCard>
      <ProtoCard title="Plan: what if I spend less?">
        <WhatIf
          categories={spending.map((l) => ({ name: l.name, monthly: l.amount.div(active).toFixed(2) }))}
          average={average.toFixed(2)}
          income={earned.div(active).toFixed(2)}
          cash={cash ? cash.toFixed(2) : null}
        />
      </ProtoCard>
      {children}
    </div>
  );
}
