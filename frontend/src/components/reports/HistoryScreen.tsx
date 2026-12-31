import type { ReactNode } from "react";

import { NetWorthTabs } from "@/components/home/HomeSubTabs";
import { MoneyInOutChart, NetWorthChart } from "@/components/charts/NetWorthCharts";
import { ChangeExplanation } from "@/components/networth/ChangeExplanation";
import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/Page";
import { type CashFlowSeries, type Explanation, type History, dateWords } from "@/lib/networth";

/** Home > Over time (the prototype's history page): scope, date range, then the two charts. */
export function HistoryScreen({
  controls,
  history,
  flow,
  from,
  to,
  today,
  chosen,
  explanation,
  path = "/net-worth/history",
  children,
}: {
  controls: ReactNode;
  history: History | null;
  flow: CashFlowSeries | null;
  from: string;
  to: string;
  today: string;
  chosen: { scope: string; basis: string; as_of: string };
  explanation: Explanation | null;
  /** The page this is on, so the date range reloads it. */
  path?: string;
  children?: ReactNode;
}) {
  return (
    <div className="space-y-4">
      <PageHeader title="Net worth over time" />
      <NetWorthTabs current="history" />
      {controls}
      <DateRangeForm path={path} from={from} to={to} today={today} hidden={{ scope: chosen.scope, basis: chosen.basis, as_of: chosen.as_of }} />
      <NetWorthChart history={history} note={`From ${dateWords(from)} to ${dateWords(to)}, one point for each month.`} />
      <MoneyInOutChart flow={flow} />
      {explanation ? <ChangeExplanation explanation={explanation} /> : null}
      {children}
    </div>
  );
}

/** From and To dates that reload the page with them in the address. */
export function DateRangeForm({
  path,
  from,
  to,
  today,
  hidden = {},
}: {
  path: string;
  from: string;
  to: string;
  today: string;
  hidden?: Record<string, string>;
}) {
  return (
    <form action={path} method="get" aria-label="Choose your own dates" className="flex flex-wrap items-end gap-3">
      {Object.entries(hidden).map(([name, value]) => (value ? <input key={name} type="hidden" name={name} value={value} /> : null))}
      <label className="space-y-1 text-sm">
        <span className="block text-fg-secondary">From</span>
        <input type="date" name="from" defaultValue={from} max={today} required className={FIELD} />
      </label>
      <label className="space-y-1 text-sm">
        <span className="block text-fg-secondary">To</span>
        <input type="date" name="to" defaultValue={to} max={today} required className={FIELD} />
      </label>
      <button type="submit" className={BUTTON_SECONDARY}>
        Show dates
      </button>
    </form>
  );
}
