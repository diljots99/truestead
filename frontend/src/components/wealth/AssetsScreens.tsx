import Link from "next/link";
import type { ReactNode } from "react";

import { CoverageText } from "@/components/assets/CoverageText";
import { ValueLabel } from "@/components/assets/ValueLabel";
import { Money } from "@/components/Money";
import { LinkButton, NotAvailableYet, PageHeader, ProtoTable, SectionCard, StatGrid, StatusChip } from "@/components/ui/Page";
import { type AssetTotals, type AssetView, type CoverageView, CATEGORY_LABEL, COVERAGE_WORDS, type SuggestionView } from "@/lib/assets";
import { displayDate } from "@/lib/dates";

import { SuggestionActions } from "./SuggestionActions";
import { WealthSubNav } from "./WealthSubNav";

/** "Mar 2027" style month and year, for when a cover ends. */
function coverUntil(c: CoverageView): ReactNode {
  if (!c.has_cover && c.status === "unknown") return "Unknown";
  if (c.covered_until) return c.status === "expired" ? `Ended ${displayDate(c.covered_until)}` : displayDate(c.covered_until);
  return COVERAGE_WORDS[c.status];
}

/** Assets > Assets: things you own with cost, value and cover. */
export function AssetsScreen({ items, totals }: { items: AssetView[]; totals: AssetTotals }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Assets" actions={<LinkButton href="/assets/new" primary>Add asset</LinkButton>} />
      <WealthSubNav tab="assets" current="/assets" />
      <p className="text-sm text-fg-secondary">
        Appliances are kept with their <Link className="text-fg-link underline" href="/properties">property</Link> and vehicles under{" "}
        <Link className="text-fg-link underline" href="/assets/vehicles">Vehicles</Link>, with fuel and service.
      </p>
      <StatGrid
        items={[
          { title: "Cost", value: <Money value={totals.cost} /> },
          {
            title: "Value now",
            value: <Money value={totals.value} />,
            note: totals.unknown_value_count > 0 ? `${totals.unknown_value_count} with no value yet, left out` : totals.note || undefined,
          },
        ]}
      />
      <ProtoTable
        caption="Things you own"
        columns={[{ h: "Asset" }, { h: "Kind" }, { h: "Cost", num: true }, { h: "Value now", num: true }, { h: "Cover until" }, { h: "Action" }]}
        rows={items.map((a) => [
          <Link key="n" className="text-fg-link underline" href={`/assets/${a.id}`}>
            {a.name}
          </Link>,
          <span key="k">
            {CATEGORY_LABEL[a.category] ?? a.category}
            {a.state === "closed" ? <span className="block text-fg-secondary">Closed</span> : null}
          </span>,
          a.capitalised ? <Money key="c" value={a.cost} /> : "Not counted",
          <ValueLabel key="v" value={a.current_value} />,
          coverUntil(a.coverage),
          a.state === "closed" ? (
            <StatusChip key="a">Disposed</StatusChip>
          ) : (
            <Link key="a" className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken" href={`/assets/${a.id}`}>
              Dispose<span className="sr-only"> {a.name}</span>
            </Link>
          ),
        ])}
        empty="You haven't added an asset yet. Start from something you bought."
      />
    </div>
  );
}

/** Assets > Add asset. */
export function NewAssetScreen({ form }: { form: ReactNode }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Add an asset" />
      <WealthSubNav tab="assets" current="/assets/new" />
      {form}
    </div>
  );
}

/** Assets > One asset: overview, value history and the forms for a value, cover and disposal. */
export function AssetScreen({ asset, valuation, disposal }: { asset: AssetView; valuation: ReactNode; disposal: ReactNode | null }) {
  const events: [string, string, ReactNode][] = [];
  if (asset.purchase_date) events.push([asset.purchase_date, "Purchase", asset.capitalised ? <Money key="p" value={asset.cost} /> : "Not counted as an asset"]);
  if (asset.current_value.value_date && asset.current_value.value) events.push([asset.current_value.value_date, "Valuation", <Money key="v" value={asset.current_value.value} />]);
  events.sort((a, b) => a[0].localeCompare(b[0]));
  return (
    <div className="space-y-4">
      <p>
        <Link className="text-fg-link underline" href="/assets">
          ← All assets
        </Link>
      </p>
      <PageHeader
        title={asset.name}
        description={`${CATEGORY_LABEL[asset.category] ?? asset.category}${asset.state === "closed" ? " · Closed" : ""}${asset.serial_last4 ? ` · serial ending ${asset.serial_last4}` : ""}`}
      />
      <StatGrid
        items={[
          { title: "Value now", value: <ValueLabel value={asset.current_value} /> },
          { title: "Cost", value: asset.capitalised ? <Money value={asset.cost} /> : "Not counted as an asset" },
          { title: "Cover", value: <CoverageText coverage={asset.coverage} /> },
        ]}
      />
      <ProtoTable
        caption="What happened to it"
        columns={[{ h: "Date" }, { h: "What" }, { h: "Amount", num: true }]}
        rows={events.map(([d, w, a]) => [displayDate(d), w, a])}
        empty="Nothing recorded yet."
      />
      <SectionCard title="Save a valuation">{valuation}</SectionCard>
      <NotAvailableYet>Service visits, who funded it and claims are not stored on an asset yet.</NotAvailableYet>
      {disposal ? <SectionCard title="Dispose of this asset">{disposal}</SectionCard> : null}
    </div>
  );
}

interface WarrantyRow extends CoverageView {
  asset_id: string;
  name: string;
}

/** Assets > Warranties: warranties and service covers, ending soonest first. */
export function WarrantiesScreen({ items, dueSoon, windowDays }: { items: WarrantyRow[]; dueSoon: WarrantyRow[]; windowDays: number }) {
  const due = new Set(dueSoon.map((d) => d.asset_id));
  const sorted = [...items].sort((a, b) => (a.covered_until ?? "9999").localeCompare(b.covered_until ?? "9999"));
  return (
    <div className="space-y-4">
      <PageHeader title="Warranties" />
      <WealthSubNav tab="assets" current="/warranties" />
      <ProtoTable
        caption={`Warranties and service covers; ${dueSoon.length === 0 ? "none end" : `${dueSoon.length} end`} in the next ${windowDays} days`}
        columns={[{ h: "Asset" }, { h: "Cover" }, { h: "Ends" }, { h: "Action" }]}
        rows={sorted.map((r) => [
          <Link key="n" className="text-fg-link underline" href={`/assets/${r.asset_id}`}>
            {r.name}
          </Link>,
          <CoverageText key="c" coverage={r} />,
          r.covered_until ? displayDate(r.covered_until) : "Unknown",
          due.has(r.asset_id) || r.status === "expired" ? (
            <Link key="a" className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken" href={`/assets/${r.asset_id}`}>
              Renew<span className="sr-only"> {r.name}</span>
            </Link>
          ) : (
            "–"
          ),
        ])}
        empty="No warranties yet. Add a warranty card to an asset to see it here."
      />
    </div>
  );
}

/** Assets > Suggestions: purchases in your records that look like assets. */
export function SuggestionsScreen({ items }: { items: SuggestionView[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Asset suggestions" />
      <WealthSubNav tab="assets" current="/assets/suggestions" />
      <ProtoTable
        caption="Purchases that look like assets"
        columns={[{ h: "Purchase" }, { h: "Amount", num: true }, { h: "Action" }]}
        rows={items.map((s) => [
          <span key="p">
            {s.merchant || "A purchase"}, {displayDate(s.entry_date)}
            <span className="block text-fg-secondary">{s.reason}</span>
          </span>,
          <Money key="a" value={s.amount} />,
          <SuggestionActions key="x" id={s.id} />,
        ])}
        empty="No purchases look like assets right now."
      />
    </div>
  );
}
