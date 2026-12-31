import { NetWorthBreakdown } from "@/components/home/NetWorthBreakdown";
import { HistoryScreen } from "@/components/reports/HistoryScreen";
import type { BalanceSheet, CashFlowSeries, Explanation, History } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";
import { monthStart } from "@/lib/reportPeriods";
import { requestToday } from "@/lib/today";

const day = (v: string | string[] | undefined) => (typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "");

/** New design: the prototype's scope bar, date range and two charts, and on /net-worth the breakdown. */
export async function ChartsView({
  searchParams,
  path,
  breakdown = false,
}: {
  searchParams: SearchParams;
  path: string;
  breakdown?: boolean;
}) {
  const q = await searchParams;
  const chosen = await chosenFrom(searchParams);
  const today = await requestToday();
  const to = day(q.to) && day(q.to) <= today ? day(q.to) : today;
  const from = day(q.from) && day(q.from) <= to ? day(q.from) : monthStart(to, -11);
  const [history, flow, explanation, controls, sheet] = await Promise.all([
    dashboardGet<History>("/history", chosen, `granularity=month&from=${from}&to=${to}&mark_viewed=true`),
    dashboardGet<CashFlowSeries>("/cash-flow", chosen, `from=${from.slice(0, 7)}&to=${to.slice(0, 7)}`),
    dashboardGet<Explanation>("/history/explanation", chosen, `period_start=${from}&period_end=${to}`),
    Controls({ path, chosen, keep: { from, to }, note: { today } }),
    breakdown ? dashboardGet<BalanceSheet>("/balance-sheet", chosen) : null,
  ]);
  return (
    <HistoryScreen
      path={path}
      controls={controls}
      history={history}
      flow={flow}
      from={from}
      to={to}
      today={today}
      chosen={chosen}
      explanation={explanation}
    >
      {breakdown ? <NetWorthBreakdown sheet={sheet} /> : null}
    </HistoryScreen>
  );
}
