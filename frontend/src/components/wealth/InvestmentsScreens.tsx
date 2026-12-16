import Link from "next/link";
import type { ReactNode } from "react";

import { HoldingValueCell } from "@/components/investments/HoldingValueCell";
import { PledgeActions } from "@/components/investments/PledgeActions";
import { MatchButton, ResolveButtons } from "@/components/investments/ResolveButtons";
import { Money } from "@/components/Money";
import { EmptyState } from "@/components/ui/EmptyState";
import { LinkButton, NotAvailableYet, PageHeader, ProtoTable, SectionCard, StatGrid, StatusChip } from "@/components/ui/Page";
import { displayDate } from "@/lib/dates";
import {
  type AllocationView,
  type CashLegRow,
  type DiscrepancyRow,
  type HoldingView,
  type LotRow,
  type PortfolioSummary,
  type RetirementRow,
  type ReturnsResult,
  type SipRow,
  classWords,
  holdingPeriodWords,
  percentWords,
  sipStatusWords,
} from "@/lib/investments";

import { AllocationChart } from "@/components/investments/AllocationChart";
import { WealthSubNav } from "./WealthSubNav";

const KIND_WORDS: Record<string, string> = {
  mutual_fund: "Mutual fund",
  stock: "Stock",
  etf: "ETF",
  reit_invit: "REIT or InvIT",
  bond: "Bond",
  sgb: "Sovereign gold bond",
  nps: "NPS scheme",
  unlisted_share: "Unlisted shares",
  p2p: "Peer-to-peer lending",
  post_office: "Post Office scheme",
  other_manual: "Something else",
  ppf: "PPF",
  epf: "EPF",
  physical_metal: "Gold or silver",
  digital_metal: "Digital gold",
};

/** A holding's kind in plain words. */
export function kindWords(kind: string): string {
  return KIND_WORDS[kind] ?? kind.replace(/_/g, " ");
}

const inr = (amount: string) => ({ amount, currency: "INR" });

/** Investments > Holdings: what you hold, what you put in and what it is worth. */
export function HoldingsScreen({ summary }: { summary: PortfolioSummary }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Holdings" actions={<LinkButton href="/investments/holdings/new" primary>Add a holding</LinkButton>} />
      <WealthSubNav tab="investments" current="/investments" />
      {summary.holdings.length === 0 ? (
        <EmptyState
          title="No holdings yet"
          body="Add a holding to see what you put in and what it is worth. Or import a statement."
          action={<LinkButton href="/investments/import">Import a statement</LinkButton>}
        />
      ) : (
        <>
          <StatGrid
            items={[
              { title: "Put in", value: <Money value={summary.total_cost} /> },
              { title: "Worth", value: <Money value={summary.total_value} />, note: summary.unvalued_count > 0 ? `${summary.unvalued_count} not valued yet, left out` : undefined },
              { title: "Gain", value: <Money value={summary.total_gain} /> },
            ]}
          />
          <ProtoTable
            caption="Holdings"
            columns={[{ h: "Name" }, { h: "Kind" }, { h: "Put in", num: true }, { h: "Worth", num: true }, { h: "Valued on" }]}
            rows={summary.holdings.map((h) => [
              <Link key="n" className="text-fg-link underline" href={`/investments/holdings/${h.id}`}>
                {h.display_name}
              </Link>,
              kindWords(h.kind),
              <Money key="c" value={h.cost} />,
              h.unvalued || !h.value ? (
                <span key="w">
                  <Money value={null} />{" "}
                  <Link className="text-fg-link underline" href={`/investments/holdings/${h.id}`}>
                    Add value <span className="sr-only">for {h.display_name}</span>
                  </Link>
                </span>
              ) : (
                <Money key="w" value={h.value} />
              ),
              h.value_date ? displayDate(h.value_date) : "Never",
            ])}
          />
          <p className="text-sm text-fg-secondary">{summary.label}</p>
        </>
      )}
    </div>
  );
}

/** Investments > Allocation: where your investments are against your target; the target editor is below. */
export function AllocationScreen({ allocation, editor }: { allocation: AllocationView; editor: ReactNode }) {
  const valueOf = new Map(allocation.classes.map((c) => [c.asset_class, c]));
  const drift = new Map(allocation.drift.map((d) => [d.asset_class, d]));
  const codes = [...new Set([...allocation.classes.map((c) => c.asset_class), ...allocation.drift.map((d) => d.asset_class)])];
  return (
    <div className="space-y-4">
      <PageHeader title="Allocation" />
      <WealthSubNav tab="investments" current="/investments/allocation" />
      {allocation.classes.length > 0 ? (
        <div className="rounded-card border border-line-subtle bg-surface p-4">
          <AllocationChart allocation={allocation} hideTable />
        </div>
      ) : null}
      <ProtoTable
        caption="Where your investments are, against your target"
        columns={[{ h: "Asset class" }, { h: "Now", num: true }, { h: "Value", num: true }, { h: "Target", num: true }, { h: "Difference", num: true }]}
        rows={codes.map((code) => {
          const c = valueOf.get(code);
          const d = drift.get(code);
          const target = d?.target_percent ?? allocation.target[code];
          const diff = d && target !== undefined ? Number(d.actual_percent) - Number(target) : null;
          return [
            classWords(code),
            c ? `${c.percent}%` : "Unknown",
            c ? <Money key="v" value={c.value} /> : <Money key="v" value={null} />,
            target !== undefined ? `${target}%` : "Not set",
            diff === null ? "Unknown" : `${diff > 0 ? "+" : diff < 0 ? "−" : ""}${Math.abs(diff).toFixed(2)}%`,
          ];
        })}
        empty="Nothing to compare yet. Add holdings and set a target."
      />
      {allocation.unvalued.length > 0 ? (
        <p className="text-sm text-fg-secondary">{allocation.unvalued.length} holding(s) have no value yet and are left out, not counted as ₹0.</p>
      ) : null}
      <SectionCard title="Save target">{editor}</SectionCard>
    </div>
  );
}

/** Investments > Returns: since the start and this financial year (the app works returns out for the whole portfolio). */
export function ReturnsScreen({ all, fy }: { all: ReturnsResult | null; fy: ReturnsResult | null }) {
  const rate = (r: ReturnsResult | null) => (r ? percentWords(r.xirr) : "Unknown");
  return (
    <div className="space-y-4">
      <PageHeader title="Returns" />
      <WealthSubNav tab="investments" current="/investments/returns" />
      <ProtoTable
        caption="Returns since the start and by financial year"
        columns={[{ h: "Holding" }, { h: "Since the start", num: true }, { h: "This financial year", num: true }]}
        rows={[["All holdings together", `${rate(all)} a year`, rate(fy)]]}
      />
      {all && all.xirr === null && all.xirr_reason ? <p className="text-sm text-fg-secondary">{all.xirr_reason}</p> : null}
      <NotAvailableYet>Returns are worked out for the whole portfolio. A return for each holding is not stored yet.</NotAvailableYet>
      {all ? <p className="text-sm text-fg-secondary">{all.label}</p> : null}
    </div>
  );
}

/** Investments > SIPs: regular investments and whether each instalment arrived. */
export function SipsScreen({ sips, thisMonth }: { sips: SipRow[]; thisMonth: string }) {
  return (
    <div className="space-y-4">
      <PageHeader title="SIPs" />
      <WealthSubNav tab="investments" current="/investments/sips" />
      <ProtoTable
        caption="Regular investments"
        columns={[{ h: "Fund" }, { h: "Day", num: true }, { h: "Amount", num: true }, { h: "This month" }, { h: "State" }]}
        rows={sips.map((s) => {
          const missed = s.months_missed.includes(thisMonth);
          return [
            s.holding_name,
            String(s.day_of_month),
            <Money key="a" value={inr(s.amount)} />,
            <StatusChip key="m" tone={missed ? "warning" : "neutral"}>{missed ? "Missed" : "Not missed"}</StatusChip>,
            <span key="s">
              {sipStatusWords(s.status)}, {s.instalments_made} paid
              {s.months_missed.length > 0 ? <span className="block text-warning-fg">Missed: {s.months_missed.join(", ")}</span> : null}
            </span>,
          ];
        })}
        empty="No SIPs yet. They appear when four monthly purchases in a row are found."
      />
      <NotAvailableYet>Adding or stopping a SIP by hand is not stored yet. SIPs are found from your purchases.</NotAvailableYet>
    </div>
  );
}

/** Investments > Retirement: EPF, NPS and PPF balances, this year's contributions and maturity. */
export function RetirementScreen({ accounts }: { accounts: RetirementRow[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Retirement" />
      <WealthSubNav tab="investments" current="/investments/retirement" />
      <ProtoTable
        caption="Retirement accounts"
        columns={[{ h: "Account" }, { h: "Balance", num: true }, { h: "This financial year", num: true }, { h: "Matures or vests" }]}
        rows={accounts.map((a) => [
          <span key="n">
            {a.display_name}
            <span className="block text-fg-secondary">
              {a.scheme.toUpperCase()}
              {a.tier ? `, tier ${a.tier}` : ""}
            </span>
          </span>,
          <span key="b">
            <Money value={a.balance === null ? null : inr(a.balance)} />
            {a.as_of ? <span className="block text-fg-secondary">as of {displayDate(a.as_of)}</span> : null}
          </span>,
          <Money key="c" value={inr(a.contributions_this_fy)} />,
          a.maturity_or_vesting_date ? displayDate(a.maturity_or_vesting_date) : "Not set",
        ])}
        empty="No retirement accounts yet. Add EPF, PPF or NPS as a holding."
      />
    </div>
  );
}

/** Investments > Gold and silver: items, cost, value and any loan against them. */
export function GoldScreen({ items, today }: { items: HoldingView[]; today: string }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Gold and silver" actions={<LinkButton href="/investments/gold/new" primary>Add gold or silver</LinkButton>} />
      <WealthSubNav tab="investments" current="/investments/gold" />
      <ProtoTable
        caption="Gold and silver"
        columns={[{ h: "Item" }, { h: "Who holds it" }, { h: "Cost", num: true }, { h: "Value", num: true }, { h: "Loan" }]}
        rows={items.map((h) => [
          h.display_name,
          "Not shown here",
          <Money key="c" value={h.cost} />,
          <HoldingValueCell key="v" holding={h} />,
          h.metal_item_id ? (
            <span key="l">
              {h.pledged ? <StatusChip tone="warning">Pledged</StatusChip> : "None"}
              <PledgeActions itemId={h.metal_item_id} pledged={Boolean(h.pledged)} today={today} />
            </span>
          ) : (
            "Not a physical item"
          ),
        ])}
        empty="No gold or silver yet."
      />
    </div>
  );
}

/** Investments > Differences: where your records and the statements disagree. */
export function DifferencesScreen({ rows, names }: { rows: DiscrepancyRow[]; names: Map<string, string> }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Differences with your statements" />
      <WealthSubNav tab="investments" current="/investments/discrepancies" />
      <ProtoTable
        caption="Where your records and the statements disagree"
        columns={[{ h: "Holding" }, { h: "Your units", num: true }, { h: "Statement units", num: true }, { h: "Action" }]}
        rows={rows.map((r) => [
          <span key="h">
            {names.get(r.holding_id) ?? "A holding"}
            <span className="block text-fg-secondary">As of {displayDate(r.as_of)}</span>
          </span>,
          r.platform_quantity,
          r.statement_quantity,
          <ResolveButtons key="a" discrepancyId={r.id} />,
        ])}
        empty="No differences with your statements."
      />
    </div>
  );
}

/** Investments > Unmatched payments: bank payments to investments not yet linked to a holding. */
export function UnmatchedScreen({ rows }: { rows: CashLegRow[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Unmatched investment payments" />
      <WealthSubNav tab="investments" current="/investments/cash-legs" />
      <ProtoTable
        caption="Bank payments to investments not yet linked"
        columns={[{ h: "Date" }, { h: "Description" }, { h: "What was found" }, { h: "Action" }]}
        rows={rows.map((r) => [
          displayDate(r.transaction.trade_date),
          r.transaction.description || r.transaction.type.replace(/_/g, " "),
          r.auto_linkable
            ? "One bank line fits exactly; it will be linked for you."
            : r.candidates.length > 0
              ? `${r.candidates.length} bank lines could match. Pick the right one.`
              : "No bank line found yet.",
          <span key="a" className="flex flex-wrap gap-2">
            {r.candidates.map((c) => (
              <MatchButton key={`${c.entry_id}-${c.line_no}`} transactionId={r.transaction.id} entryId={c.entry_id} lineNo={c.line_no} />
            ))}
          </span>,
        ])}
        empty="Every investment is matched to a bank line."
      />
    </div>
  );
}

/** A plain page that holds one existing form or uploader under the Investments tab. */
export function InvestmentsFormScreen({ title, current, children }: { title: string; current: string; children: ReactNode }) {
  return (
    <div className="space-y-4">
      <PageHeader title={title} />
      <WealthSubNav tab="investments" current={current} />
      {children}
    </div>
  );
}

/** Investments > One holding: value and cost, the lots, transactions, then the forms. */
export function HoldingScreen({
  holding,
  lots,
  transactions,
  forms,
}: {
  holding: HoldingView;
  lots: LotRow[];
  transactions: ReactNode;
  forms: ReactNode;
}) {
  return (
    <div className="space-y-4">
      <p>
        <Link className="text-fg-link underline" href="/investments">
          ← All holdings
        </Link>
      </p>
      <PageHeader title={holding.display_name} description={kindWords(holding.kind)} />
      <StatGrid
        items={[
          { title: "Value", value: <HoldingValueCell holding={holding} /> },
          { title: "Cost", value: <Money value={holding.cost} /> },
        ]}
      />
      {holding.stale ? <StatusChip tone="warning">This value is out of date</StatusChip> : null}
      <ProtoTable
        caption="Units bought, oldest first"
        columns={[{ h: "Bought on" }, { h: "Units left", num: true }, { h: "Cost", num: true }, { h: "Held for" }]}
        rows={lots.map((l) => [
          <span key="d">
            {displayDate(l.acquired_on)}
            {l.bonus ? <span className="block text-fg-secondary">bonus units</span> : null}
          </span>,
          `${l.remaining_units} of ${l.original_units}`,
          <Money key="c" value={inr(l.cost)} />,
          holdingPeriodWords(l.holding_period_days),
        ])}
        empty="No units are held, so there are no lots."
      />
      <SectionCard title="Transactions">{transactions}</SectionCard>
      {forms}
    </div>
  );
}
