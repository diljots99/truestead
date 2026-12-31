import Link from "next/link";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { type ActionRow, ActionList, SectionCard, StatTile } from "@/components/ui/Page";
import type { HomeAttention } from "@/lib/homeAttention";
import { type Dashboard, dateWords, type Line, trackedWords } from "@/lib/networth";

export interface WaitingCounts {
  /** Lines with no category yet, or null when it could not be read. */
  uncategorised: number | null;
  /** Possible transfers waiting for a yes or no, or null when it could not be read. */
  transfers: number | null;
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** The kinds behind a total, for the line under it: "Bank accounts, Mutual funds". */
function kinds(lines: Line[]): string {
  return lines.length > 0 ? lines.map((l) => l.label).join(", ") : "Nothing recorded yet";
}

/** Everything on Home in the new design, in the prototype's order: four figures, what needs you, the month so far. */
export function NewHomeSummary({
  data,
  waiting,
  attention,
}: {
  data: Dashboard;
  waiting: WaitingCounts;
  attention: HomeAttention;
}) {
  const sheet = data.balance_sheet;
  const flow = data.cash_flow;
  const rows: ActionRow[] = [];
  if (waiting.uncategorised) {
    rows.push({
      id: "cat",
      text: `${plural(waiting.uncategorised, "transaction needs", "transactions need")} a category`,
      action: "Review",
      href: "/review",
    });
  }
  if (waiting.transfers) {
    rows.push({
      id: "xfer",
      text: `${plural(waiting.transfers, "possible transfer", "possible transfers")} to confirm`,
      action: "Check",
      href: "/transfers",
    });
  }
  if (data.liquidity.dues.length > 0) {
    rows.push({
      id: "dues",
      text: (
        <>
          {plural(data.liquidity.dues.length, "bill", "bills")} due in the next {data.liquidity.dues_window_days} days,{" "}
          <Money value={data.liquidity.dues_total} />
        </>
      ),
      action: "Open bills",
      href: "/upcoming",
    });
  }
  if (attention.rentOverdue) {
    rows.push({
      id: "rent",
      text: (
        <>
          <Money value={{ amount: attention.rentOverdue, currency: "INR" }} /> rent is overdue
        </>
      ),
      action: "See rent",
      href: "/property/rent",
    });
  }
  if (sheet.unknown_items.length > 0) {
    rows.push({
      id: "unknown",
      text: `${plural(sheet.unknown_items.length, "item has", "items have")} no current value`,
      action: "Add values",
      href: "/net-worth",
    });
  }
  if (attention.appliances) {
    rows.push({
      id: "appliances",
      text: `${plural(attention.appliances, "appliance needs", "appliances need")} a service or cover renewal`,
      action: "See appliances",
      href: "/property/appliances?f=attention",
    });
  }
  if (attention.vehicles) {
    rows.push({
      id: "vehicles",
      text: `${plural(attention.vehicles, "vehicle needs", "vehicles need")} insurance, a certificate or a service`,
      action: "See vehicles",
      href: "/assets/vehicles",
    });
  }
  return (
    <div className="space-y-4">
      {data.is_past ? (
        <p className="text-sm text-fg-secondary">How things stood on {dateWords(data.as_of)}.</p>
      ) : null}
      {sheet.nothing_recorded ? (
        <p className="max-w-reading text-fg-secondary">
          Nothing is recorded yet. Add an account to see what you own and what you owe.
        </p>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
          <StatTile
            title="What you own (assets)"
            value={<Money value={sheet.assets_total} />}
            note={kinds(sheet.asset_lines)}
            href="/net-worth"
          />
          <StatTile
            title="What you owe (liabilities)"
            value={<Money value={sheet.liabilities_total} />}
            note={kinds(sheet.liability_lines)}
            href="/loans"
          />
          <StatTile
            title="Net worth (equity)"
            value={<Money value={sheet.net_worth} />}
            note={
              sheet.complete
                ? data.not_yet_tracked.length > 0
                  ? `Not tracked yet: ${data.not_yet_tracked.map(trackedWords).join(", ")}`
                  : "Complete"
                : `Incomplete: ${plural(sheet.unknown_items.length, "value", "values")} unknown`
            }
            href="/net-worth/history"
          />
          <StatTile
            title="Cash you can use"
            value={<Money value={data.liquidity.immediately_available} />}
            note="Bank accounts and cash"
            href="/net-worth/liquidity"
          />
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-2">
        <SectionCard title="Needs you">
          <ActionList rows={rows} emptyText="All caught up" />
        </SectionCard>
        <SectionCard title="This month so far">
          <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
            <dt className="text-fg-secondary">Money in (income)</dt>
            <dd className="text-right">
              <Money value={flow.income} />
            </dd>
            <dt className="text-fg-secondary">Money out (expenses)</dt>
            <dd className="text-right">
              <Money value={flow.expenses} />
            </dd>
            <dt className="text-fg-secondary">Difference (net income)</dt>
            <dd className="text-right">
              <Money value={flow.net_savings} flow="in" />
            </dd>
          </dl>
          {flow.unknown_contribution_notice ? (
            <p className="text-sm text-fg-secondary">{flow.unknown_contribution_notice}</p>
          ) : null}
        </SectionCard>
      </div>
      <p>
        <Link className="text-fg-link underline" href="/full-picture">
          Full picture: assets, liabilities, income and expenses on one page
        </Link>
      </p>
      {sheet.unknown_items.length > 0 ? (
        <Alert tone="warning" title="Not counted (unknown, not zero)">
          {sheet.unknown_items.map((i) => i.label).join(", ")}.
        </Alert>
      ) : null}
    </div>
  );
}
