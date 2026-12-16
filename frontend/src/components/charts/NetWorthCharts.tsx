import Decimal from "decimal.js";

import { ColumnChart } from "@/components/charts/Bars";
import { LineChart } from "@/components/charts/LineChart";
import { ChartKey, Numbers } from "@/components/charts/Parts";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { ProtoTable, SectionCard } from "@/components/ui/Page";
import { type ApiMoney, formatMoney } from "@/lib/format/money";
import { type CashFlowSeries, type History, dateWords, monthWords } from "@/lib/networth";
import { monthTick } from "@/lib/reportPeriods";

const plot = (amount: string) => new Decimal(amount).toNumber();
const num = (m: ApiMoney | null) => (m ? plot(m.amount) : null);
const words = (m: ApiMoney | null) => (m ? formatMoney(m).text : "Unknown");

/** Net worth over time: assets, liabilities and net worth on one axis, with its table. */
export function NetWorthChart({ history, note }: { history: History | null; note?: string }) {
  const points = history?.points.filter((p) => !p.nothing_recorded) ?? [];
  const first = points[0];
  const last = points[points.length - 1];
  const names = ["Net worth (equity)", "Assets (what you own)", "Liabilities (what you owe)"];
  return (
    <SectionCard title="Net worth over time">
      {note ? <p className="text-sm text-fg-secondary">{note}</p> : null}
      {history === null ? (
        <Alert tone="danger" title="Couldn't load the history">
          Try again in a moment.
        </Alert>
      ) : points.length === 0 ? (
        <p className="text-fg-secondary">Nothing was recorded in this period yet.</p>
      ) : (
        <>
          <LineChart
            label="Net worth"
            summary={`Net worth from ${words(first.net_worth)} on ${dateWords(first.period_end)} to ${words(last.net_worth)} on ${dateWords(last.period_end)}. Assets ${words(first.assets)} to ${words(last.assets)}. Liabilities ${words(first.liabilities)} to ${words(last.liabilities)}.`}
            dates={points.map((p) => monthTick(p.period_end))}
            series={[
              { name: names[0], values: points.map((p) => num(p.net_worth)) },
              { name: names[1], values: points.map((p) => num(p.assets)) },
              { name: names[2], values: points.map((p) => num(p.liabilities)) },
            ]}
          />
          <ChartKey items={names} line />
          {points.some((p) => p.incomplete) ? (
            <p className="text-sm text-fg-secondary">Some dates are incomplete. The table says why.</p>
          ) : null}
          <Numbers>
            <ProtoTable
              caption="Net worth over time"
              columns={[{ h: "Date" }, { h: "Assets", num: true }, { h: "Liabilities", num: true }, { h: "Net worth", num: true }, { h: "Note" }]}
              rows={points.map((p) => [
                dateWords(p.period_end),
                <Money key="a" value={p.assets} />,
                <Money key="l" value={p.liabilities} />,
                <Money key="n" value={p.net_worth} />,
                p.incomplete_reason ?? "",
              ])}
            />
          </Numbers>
        </>
      )}
    </SectionCard>
  );
}

/** Money in and money out, one pair of columns for each month, with its table. */
export function MoneyInOutChart({ flow }: { flow: CashFlowSeries | null }) {
  // Months before the first record are all zero: leave them off.
  const all = flow?.months ?? [];
  const start = all.findIndex((m) => plot(m.income.amount) !== 0 || plot(m.expenses.amount) !== 0);
  const months = start < 0 ? [] : all.slice(start);
  const names = ["Money in (income)", "Money out (expenses)"];
  return (
    <SectionCard title="Money in and money out">
      <p className="text-sm text-fg-secondary">
        Income and expenses for each month. Loan principal and transfers between your accounts are left out.
      </p>
      {flow === null ? (
        <Alert tone="danger" title="Couldn't load money in and out">
          Try again in a moment.
        </Alert>
      ) : months.length === 0 ? (
        <p className="text-fg-secondary">No money in or out recorded in this period.</p>
      ) : (
        <>
          <ColumnChart
            label="Money in and money out"
            summary={`Money in and money out for each month. ${months.map((m) => `${monthWords(m.month)}: in ${words(m.income)}, out ${words(m.expenses)}`).join("; ")}`}
            periods={months.map((m) => monthTick(m.month))}
            series={[
              { name: names[0], values: months.map((m) => plot(m.income.amount)) },
              { name: names[1], values: months.map((m) => plot(m.expenses.amount)) },
            ]}
          />
          <ChartKey items={names} />
          <Numbers>
            <ProtoTable
              caption="Money in and money out"
              columns={[{ h: "Month" }, { h: names[0], num: true }, { h: names[1], num: true }, { h: "Left over (net income)", num: true }]}
              rows={months.map((m) => [
                `${monthWords(m.month)}${m.month_to_date ? " (so far)" : ""}`,
                <Money key="i" value={m.income} />,
                <Money key="o" value={m.expenses} />,
                <Money key="n" value={m.net_savings} />,
              ])}
            />
          </Numbers>
        </>
      )}
    </SectionCard>
  );
}
