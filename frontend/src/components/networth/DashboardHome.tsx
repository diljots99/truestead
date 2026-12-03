import { BalanceSheetView } from "@/components/networth/BalanceSheetView";
import { FigureCard } from "@/components/networth/FigureCard";
import { FreshnessLine } from "@/components/networth/FreshnessLine";
import { NotYetTracked } from "@/components/networth/NotYetTracked";
import { ProjectionFrame } from "@/components/networth/ProjectionFrame";
import { UnknownPanel } from "@/components/networth/UnknownPanel";
import { CashFlowView } from "@/components/networth/CashFlowView";
import { Alert } from "@/components/ui/Alert";
import { type Dashboard, dateWords } from "@/lib/networth";

/** The five questions on one screen: what you own, what you owe, net worth, what is available and
 * what you saved. Every figure comes from one consistent read on the server. */
export function DashboardHome({ data }: { data: Dashboard }) {
  const sheet = data.balance_sheet;
  const counted = (n: number, what: string) =>
    n > 0 ? `Not counting ${n} ${n === 1 ? "item" : "items"} with no ${what} yet` : undefined;
  return (
    <div className="space-y-6">
      {data.is_past ? (
        <Alert tone="info" title={`Showing ${dateWords(data.as_of)}`}>
          This is how things stood on that day, not today.
          {data.locked_through ? ` Records up to ${dateWords(data.locked_through)} are locked.` : ""}
        </Alert>
      ) : null}
      {data.changed_since_viewed.length > 0 ? (
        <Alert tone="info" title="Changed since you last looked">
          {data.changed_since_viewed.length}{" "}
          {data.changed_since_viewed.length === 1 ? "record was" : "records were"} added or corrected for
          dates in this view.
        </Alert>
      ) : null}
      {sheet.nothing_recorded ? (
        <p className="max-w-reading text-fg-secondary">
          Nothing is recorded yet. Add an account to see what you own and what you owe.
        </p>
      ) : (
        <>
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
            <FigureCard
              title="What you own"
              value={sheet.assets_total}
              split={sheet.assets_status_split}
              note={counted(sheet.excludes_assets, "value")}
              href="/net-worth"
            />
            <FigureCard
              title="What you owe"
              value={sheet.liabilities_total}
              split={sheet.liabilities_status_split}
              note={counted(sheet.excludes_liabilities, "amount")}
              href="/net-worth"
            />
            <FigureCard
              title="Net worth"
              value={sheet.net_worth}
              note={sheet.complete ? undefined : "Some items are not counted yet"}
              href="/net-worth/history"
              linkLabel="See how it changed"
            />
            <FigureCard
              title="Available now"
              value={data.liquidity.immediately_available}
              note="Money you can spend today"
              href="/net-worth/liquidity"
              linkLabel="See what is available"
            />
          </div>
          <div className="grid gap-3 lg:grid-cols-2">
            <CashFlowView flow={data.cash_flow} />
            <UnknownPanel items={sheet.unknown_items} />
          </div>
          <FreshnessLine freshness={data.freshness} />
          {sheet.unavailable_sources.length > 0 ? (
            <Alert tone="warning" title="Some sources couldn't be read">
              {sheet.unavailable_sources.join(", ")}: their items are shown as unknown, not zero.
            </Alert>
          ) : null}
          <details>
            <summary className="cursor-pointer text-sm">Show every line</summary>
            <div className="mt-3">
              <BalanceSheetView sheet={sheet} />
            </div>
          </details>
        </>
      )}
      <ProjectionFrame tile={data.forecast} />
      <NotYetTracked kinds={data.not_yet_tracked} />
    </div>
  );
}
