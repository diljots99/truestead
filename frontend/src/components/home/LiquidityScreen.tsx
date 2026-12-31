import Decimal from "decimal.js";
import Link from "next/link";
import type { ReactNode } from "react";

import { NetWorthTabs } from "@/components/home/HomeSubTabs";
import { Money } from "@/components/Money";
import { rupees } from "@/components/reports/categoryMath";
import { Alert } from "@/components/ui/Alert";
import { PageHeader, ProtoTable, StatGrid } from "@/components/ui/Page";
import { type Due, type Liquidity, dateWords } from "@/lib/networth";

const SOURCES = [
  ["immediately_available", "Bank and cash", "Today"],
  ["accessible_with_notice", "Money that needs notice", "After the notice period"],
  ["locked", "Locked savings", "Locked in"],
] as const;

const dueRow = (d: Due): ReactNode[] => [
  d.link ? (
    <Link key="l" className="text-fg-link underline" href={d.link}>
      {d.label}
    </Link>
  ) : (
    d.label
  ),
  dateWords(d.due_date),
  <Money key="m" value={d.amount} />,
];

/** Home > What is available (the prototype's liquidity page). `deposits` is what is held from
 * tenants and owed back, or null when the property records could not be read. */
export function LiquidityScreen({
  controls,
  liquidity,
  deposits,
}: {
  controls: ReactNode;
  liquidity: Liquidity | null;
  deposits: string | null;
}) {
  return (
    <div className="space-y-4">
      <PageHeader title="What is available" />
      <NetWorthTabs current="liquidity" />
      {controls}
      {liquidity ? (
        <Body liquidity={liquidity} deposits={deposits} />
      ) : (
        <Alert tone="danger" title="Couldn't load what is available">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}

function Body({ liquidity, deposits }: { liquidity: Liquidity; deposits: string | null }) {
  const days = liquidity.dues_window_days;
  const after = new Decimal(liquidity.available_after_dues.amount).minus(deposits ?? 0);
  const unknown = SOURCES.reduce((n, [key]) => n + liquidity.tiers[key].unknown_count, 0);
  return (
    <>
      <StatGrid
        items={[
          { title: "Cash in accounts", value: <Money value={liquidity.immediately_available} /> },
          { title: `Due in ${days} days`, value: <Money value={liquidity.dues_total} /> },
          {
            title: "Deposits owed back",
            value: <Money value={deposits === null ? null : rupees(new Decimal(deposits))} />,
            note: deposits === null ? "Couldn't read the property records" : "Held from tenants",
          },
          {
            title: "Available after dues",
            value: <Money value={rupees(after)} />,
            note: deposits === null ? "Estimate, before tenant deposits" : "Estimate",
          },
        ]}
      />
      <ProtoTable
        caption="What you could use now, after what is due soon"
        columns={[{ h: "Source" }, { h: "Amount", num: true }, { h: "How quickly" }]}
        rows={SOURCES.map(([key, source, quickly]) => [source, <Money key="m" value={liquidity.tiers[key].amount} />, quickly])}
      />
      {unknown > 0 ? (
        <p className="text-sm text-fg-secondary">
          Not counting {unknown} {unknown === 1 ? "item" : "items"} with no value yet.
        </p>
      ) : null}
      <ProtoTable
        caption={`Due in the next ${days} days`}
        columns={[{ h: "What" }, { h: "Due" }, { h: "Amount", num: true }]}
        empty="Nothing is recorded as due in this time."
        rows={[...liquidity.dues, ...liquidity.dues_unknown].map(dueRow)}
      />
      {liquidity.dues_unknown.length > 0 ? (
        <p className="text-sm text-fg-secondary">Amounts that are not known yet are not taken off.</p>
      ) : null}
      {liquidity.unbilled_card_note ? (
        <p className="text-sm text-fg-secondary">
          Card spending not billed yet (<Money value={liquidity.unbilled_card_note} />) is not taken off until the
          bill arrives.
        </p>
      ) : null}
    </>
  );
}
