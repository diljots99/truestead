import Link from "next/link";
import type { ReactNode } from "react";

import { NetWorthTabs } from "@/components/home/HomeSubTabs";
import { Money } from "@/components/Money";
import { categoryLines, rupees } from "@/components/reports/categoryMath";
import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { Alert } from "@/components/ui/Alert";
import { PageHeader, ProtoTable, StatGrid } from "@/components/ui/Page";
import { type CashFlow, type CashFlowSeries, causeWords, monthWords, rateWords } from "@/lib/networth";

/** The month the page leads with: the latest full month, or the month so far when that is all there is. */
export function leadMonth(series: CashFlowSeries): CashFlow | null {
  const months = [...series.months].reverse();
  return months.find((m) => !m.month_to_date) ?? months[0] ?? null;
}

/** Home > What you saved (the prototype's savings page). `categories` is the lead month's spending by
 * category, or null when it could not be read. */
export function SavingsScreen({
  controls,
  series,
  categories,
}: {
  controls: ReactNode;
  series: CashFlowSeries | null;
  categories: CategoryTotalRow[] | null;
}) {
  return (
    <div className="space-y-4">
      <PageHeader title="What you saved" />
      <NetWorthTabs current="savings" />
      {controls}
      {series ? (
        <Body series={series} categories={categories} />
      ) : (
        <Alert tone="danger" title="Couldn't load what you saved">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}

function Body({ series, categories }: { series: CashFlowSeries; categories: CategoryTotalRow[] | null }) {
  const lead = leadMonth(series);
  if (!lead) return <p className="text-fg-secondary">No months recorded yet.</p>;
  const month = monthWords(lead.month);
  const use = lead.where_it_went;
  return (
    <>
      <StatGrid
        items={[
          { title: `Saved ${lead.month_to_date ? "so far " : ""}in ${month}`, value: <Money value={lead.net_savings} /> },
          {
            title: "Savings rate",
            value: lead.savings_rate === null ? "Unknown" : rateWords(lead.savings_rate),
            note:
              lead.unknown_contribution_notice ??
              (lead.savings_rate === null
                ? "No income is recorded for this month"
                : `Average over full months: ${rateWords(series.average_savings_rate)}`),
          },
        ]}
      />
      {categories === null ? (
        <Alert tone="danger" title="Couldn't load where it went">
          Try again in a moment.
        </Alert>
      ) : (
        <ProtoTable
          caption={`Spending by category, ${month}`}
          columns={[{ h: "Where it went" }, { h: "Amount", num: true }]}
          empty="No spending recorded in this month."
          rows={categoryLines(categories, "expense", null).map((l) => [l.name, <Money key="m" value={rupees(l.amount)} />])}
        />
      )}
      {use ? (
        <ProtoTable
          caption={`What happened to the money you saved, ${month}`}
          columns={[{ h: "Part" }, { h: "Amount", num: true }]}
          rows={[
            ["Invested", <Money key="m" value={use.net_invested} />],
            ["Loan principal paid", <Money key="m" value={use.loan_principal_repaid} />],
            ["Change in cash", <Money key="m" value={use.change_in_cash} />],
            ...use.difference_causes.map((c) => [causeWords(c.cause), <Money key="m" value={c.amount} />]),
          ]}
        />
      ) : null}
      <ProtoTable
        caption="Month by month"
        columns={[
          { h: "Month" },
          { h: "Money in", num: true },
          { h: "Money out", num: true },
          { h: "Saved", num: true },
          { h: "Savings rate", num: true },
        ]}
        rows={[...series.months].reverse().map((m) => [
          monthWords(m.month) + (m.month_to_date ? " (so far)" : ""),
          <Money key="i" value={m.income} />,
          <Money key="o" value={m.expenses} />,
          <Money key="s" value={m.net_savings} />,
          m.savings_rate === null ? "Unknown" : rateWords(m.savings_rate),
        ])}
      />
      {lead.triage_link ? (
        <p>
          <Link className="text-fg-link underline" href="/review">
            Categorise what is left to do
          </Link>
        </p>
      ) : null}
    </>
  );
}
