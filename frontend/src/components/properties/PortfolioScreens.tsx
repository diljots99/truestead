import Decimal from "decimal.js";
import Link from "next/link";
import type { ReactNode } from "react";

import { Money } from "@/components/Money";
import { NewTenantBill } from "@/components/properties/TenantBillActions";
import { MatchCredit } from "@/components/properties/MatchCredit";
import { SharedBillCalculator } from "@/components/properties/SharedBillCalculator";
import { billTone, billWords, receiptsTable } from "@/components/properties/TenancyScreens";
import { Alert } from "@/components/ui/Alert";
import {
  ActionList,
  type ActionRow,
  LinkButton,
  NotAvailableYet,
  PageHeader,
  ProtoCard,
  ProtoTable,
  StatGrid,
  StatusChip,
} from "@/components/ui/Page";
import { serverGet } from "@/lib/bff";
import { displayDate } from "@/lib/dates";
import {
  inr,
  occupancyWords,
  rentStatusWords,
  tenancyStatusWords,
  ticketStatusWords,
  usageWords,
} from "@/lib/properties";
import { toTransactionRow } from "@/lib/transactions";
import type { components } from "@/lib/api/schema";
import { loadPortfolio, owed, type Portfolio, sumStr, type TenancyView } from "@/lib/propertyPortfolio";

const money = (a: string) => <Money value={inr(a)} />;
const TONE = { received: "success", paid_in_advance: "success", partly_received: "danger", overdue: "danger", expected: "info", waived: "neutral" } as const;

function StatusFor({ status }: { status: string }) {
  return <StatusChip tone={TONE[status as keyof typeof TONE] ?? "neutral"}>{rentStatusWords(status)}</StatusChip>;
}

async function withPortfolio(render: (p: Portfolio) => ReactNode | Promise<ReactNode>): Promise<ReactNode> {
  const p = await loadPortfolio();
  if (!p) {
    return (
      <Alert tone="danger" title="Couldn't load your properties">
        Try again in a moment.
      </Alert>
    );
  }
  return await render(p);
}

const where = (t: TenancyView, p: Portfolio) => `${t.propertyName}, ${t.unit_name ?? p.units.find((u) => u.id === t.unit_id)?.name ?? ""}`;
const tenantLink = (t: TenancyView) => (
  <Link className="text-fg-link underline" href={`/properties/${t.propertyId}/tenancies/${t.id}`}>
    {t.tenant.name}
  </Link>
);
const live = (t: TenancyView) => t.status !== "closed";

export async function PropertyOverview() {
  return withPortfolio((p) => {
    const lets = p.tenancies.filter(live);
    const owedAll = sumStr(lets.map(owed));
    const thisMonth = p.tenancies.flatMap((t) => t.rent.slice(-1).map((r) => ({ t, r })));
    const expected = sumStr(thisMonth.map(({ r }) => r.amount));
    const got = sumStr(thisMonth.map(({ r }) => r.received));
    const vacant = p.units.filter((u) => !lets.some((t) => t.unit_id === u.id)).length;
    const open = p.tickets.filter((k) => k.status !== "done" && k.status !== "cancelled");
    const rows: ActionRow[] = [
      ...lets.filter((t) => new Decimal(owed(t)).gt(0)).map((t) => ({ id: `o${t.id}`, text: <>{t.tenant.name} owes {money(owed(t))}</>, action: "Open", href: `/properties/${t.propertyId}/tenancies/${t.id}` })),
      ...lets.filter((t) => t.end_date && t.end_date <= new Date(Date.now() + 60 * 864e5).toISOString().slice(0, 10)).map((t) => ({ id: `e${t.id}`, text: `${t.tenant.name}'s agreement ends ${displayDate(t.end_date!)}`, action: "Open", href: `/properties/${t.propertyId}/tenancies/${t.id}` })),
      ...open.filter((k) => k.status === "open").map((k) => ({ id: `k${k.id}`, text: `Repair: ${k.issue}`, action: "Open", href: `/properties/${k.propertyId}/tickets` })),
    ];
    return (
      <div className="space-y-4">
        <PageHeader title="Property" description="Properties, tenants, rent, deposits, utilities, repairs and appliances." actions={<LinkButton href="/assets/new" primary>Add a property</LinkButton>} />
        <StatGrid
          items={[
            { title: "Rent owed to you", value: money(owedAll), note: "Past due", href: "/property/rent" },
            { title: "Latest month collected", value: money(got), note: `of ${new Decimal(expected).toFixed(2)}`, href: "/property/rent" },
            { title: "Deposits held", value: money(sumStr(p.tenancies.map((t) => t.deposit))), note: "Owed back", href: "/property/deposits" },
            { title: "Vacant units", value: String(vacant), note: `of ${p.units.length}`, href: "/properties" },
            { title: "Open repairs", value: String(open.length), href: "/property/repairs" },
          ]}
        />
        <div className="grid gap-3 lg:grid-cols-2">
          <ProtoCard title="Needs you">
            <ActionList rows={rows} emptyText="All caught up" />
          </ProtoCard>
          <ProtoCard title="Rent this month">
            <ProtoTable caption="Latest month" columns={[{ h: "Tenant" }, { h: "Rent", num: true }, { h: "Status" }]} rows={thisMonth.map(({ t, r }) => [tenantLink(t), money(r.amount), <StatusFor key="s" status={r.status} />])} empty="No tenants yet." />
          </ProtoCard>
        </div>
      </div>
    );
  });
}

export async function TenantsScreen() {
  return withPortfolio((p) => (
    <div className="space-y-4">
      <PageHeader title="Tenants" description="Current and past tenants, what they owe and the deposit held." />
      <ProtoTable
        caption="Current and past tenants"
        columns={[{ h: "Tenant" }, { h: "Where" }, { h: "Owed now", num: true }, { h: "Deposit held", num: true }, { h: "Agreement ends" }, { h: "Status" }]}
        rows={p.tenancies.map((t) => [tenantLink(t), where(t, p), money(owed(t)), t.deposit ? money(t.deposit) : "Unknown", t.end_date ? displayDate(t.end_date) : "Open ended", <StatusChip key="s" tone={t.status === "active" ? "success" : "warning"}>{tenancyStatusWords(t.status)}</StatusChip>])}
        empty="No tenants yet. Add a tenancy from a property."
      />
    </div>
  ));
}

export async function RentScreen() {
  return withPortfolio(async (p) => {
    const months = [...new Set(p.tenancies.flatMap((t) => t.rent.map((r) => r.period)))].sort().slice(-6);
    const lets = p.tenancies;
    const latest = p.tenancies.flatMap((t) => t.rent.filter((r) => r.period === months[months.length - 1]));
    const entries = await serverGet<{ results: components["schemas"]["Entry"][] }>("/entries");
    const credits = (entries?.results ?? [])
      .map(toTransactionRow)
      .filter((r) => r.direction === "in" && !r.draft)
      .slice(0, 8)
      .map((r) => ({ value: r.id, label: `${r.date ? displayDate(r.date) : "No date"} · ${r.description} · ${r.amount.amount}` }));
    const receipts = lets.flatMap((t) => t.receipts.map((r) => ({ ...r, who: t.tenant.name })));
    return (
      <div className="space-y-4">
        <PageHeader title="Rent collection" description="Rent by month. Open a tenant for the full ledger." actions={<LinkButton href="/property/tenants" primary>Record rent received</LinkButton>} />
        <StatGrid
          items={[
            { title: "Expected for the latest month", value: money(sumStr(latest.map((r) => r.amount))) },
            { title: "Received for the latest month", value: money(sumStr(latest.map((r) => r.received))) },
            { title: "Still owed, all months", value: money(sumStr(lets.map(owed))) },
            { title: "Advance held", value: money(sumStr(lets.map((t) => t.advance))) },
          ]}
        />
        <ProtoTable
          caption="Rent by month. Open a tenant for the full ledger."
          columns={[{ h: "Tenant" }, ...months.map((m) => ({ h: m })), { h: "Owed now", num: true }]}
          rows={lets.map((t) => [
            <span key="t">
              {tenantLink(t)}
              <br />
              <span className="text-fg-secondary">{where(t, p)}</span>
            </span>,
            ...months.map((m) => {
              const r = t.rent.find((x) => x.period === m);
              return r ? <StatusFor key={m} status={r.status} /> : "–";
            }),
            money(owed(t)),
          ])}
          empty="No tenants yet."
        />
        <ProtoCard title="How old the overdue money is">
          <ProtoTable
            caption="Overdue amounts by age"
            columns={[{ h: "0 to 30 days", num: true }, { h: "31 to 60 days", num: true }, { h: "61 to 90 days", num: true }, { h: "Over 90 days", num: true }]}
            rows={[Object.keys(ageing(p)).map((k) => money(ageing(p)[k]))]}
          />
        </ProtoCard>
        <h2 className="text-lg font-semibold">Receipts</h2>
        {receiptsTable(receipts.map((r) => ({ ...r, number: `${r.number} · ${r.who}` })), "No receipts yet.")}
        <MatchCredit credits={credits} tenancies={lets.filter(live).map((t) => ({ value: t.id, label: `${t.tenant.name} (${where(t, p)})` }))} />
      </div>
    );
  });
}

function ageing(p: Portfolio): Record<string, string> {
  const keys = ["0_30", "31_60", "61_90", "90_plus"];
  const out: Record<string, string> = {};
  for (const k of keys) out[k] = sumStr(p.tenancies.map((t) => (t.arrears ? Object.entries(t.arrears).find(([b]) => b.replace(/\D/g, "") === k.replace(/\D/g, ""))?.[1] ?? null : null)));
  return out;
}

export async function DepositsScreen() {
  return withPortfolio((p) => (
    <div className="space-y-4">
      <PageHeader title="Security deposits" description="Deposits are owed back to the tenant. They are never counted as income." />
      <StatGrid items={[{ title: "Held for tenants", value: money(sumStr(p.tenancies.map((t) => t.deposit))), note: "Counted in what you owe" }, { title: "Tenancies", value: String(p.tenancies.filter(live).length), note: "not moved out" }]} />
      <ProtoTable
        caption="Deposits are owed back to the tenant."
        columns={[{ h: "Tenant" }, { h: "Unit" }, { h: "Held now", num: true }, { h: "Status" }, { h: "Action" }]}
        rows={p.tenancies.map((t) => [tenantLink(t), where(t, p), t.deposit ? money(t.deposit) : "Unknown", <StatusChip key="s" tone={t.status === "active" ? "success" : "warning"}>{tenancyStatusWords(t.status)}</StatusChip>, <Link key="a" className="text-fg-link underline" href={`/properties/${t.propertyId}/tenancies/${t.id}`}>Details<span className="sr-only"> of {t.tenant.name}&apos;s deposit</span></Link>])}
        empty="No tenancies, so no deposits."
      />
    </div>
  ));
}

export async function UtilitiesScreen() {
  return withPortfolio((p) => (
    <div className="space-y-4">
      <PageHeader title="Utilities and meters" description="Meters, their latest readings and how a main bill is shared between floors." />
      <ProtoTable
        caption="Meters"
        columns={[{ h: "Meter" }, { h: "Property" }, { h: "Serves" }, { h: "Provider" }, { h: "Action" }]}
        rows={p.meters.map((m) => [
          <span key="m">{m.utility} {m.meter_number ?? m.identifier ?? ""}<br /><span className="text-fg-secondary">{m.provider ?? "Provider not set"}</span></span>,
          <Link key="p" className="text-fg-link underline" href={`/properties/${m.propertyId}/utilities`}>{m.propertyName}</Link>,
          m.unit_id ? p.units.find((u) => u.id === m.unit_id)?.name ?? "A unit" : "Whole property",
          m.provider ?? "Not set",
          <Link key="a" className="text-fg-link underline" href={`/properties/${m.propertyId}/utilities`}>Add reading<span className="sr-only"> for meter</span></Link>,
        ])}
        empty="No meters yet. Add one from a property's Utilities page."
      />
      <SharedBillCalculator
        properties={p.properties
          .map((x) => ({
            id: x.id,
            name: x.name,
            floors: p.meters
              .filter((m) => m.propertyId === x.id && m.kind === "sub" && m.unit_id)
              .map((m) => ({
                meterId: m.id,
                unit: p.units.find((u) => u.id === m.unit_id)?.name ?? "A unit",
                tenant: p.tenancies.find((t) => t.unit_id === m.unit_id && live(t))?.tenant.name ?? null,
              })),
          }))
          .filter((x) => x.floors.length > 0)}
      />
    </div>
  ));
}

export async function TenantBillsScreen() {
  return withPortfolio((p) => {
    const rows = p.tenancies.flatMap((t) => t.bills.map((b) => ({ t, b }))).sort((x, y) => y.b.period.localeCompare(x.b.period));
    const monthName = (d: string) => new Date(d).toLocaleString("en-IN", { month: "long", year: "numeric" });
    return (
      <div className="space-y-4">
        <PageHeader title="Tenant bills" description="One bill to the tenant for rent, utilities and repayments." />
        <ProtoTable
          caption="One bill to the tenant for rent, utilities and repayments"
          columns={[{ h: "Bill" }, { h: "Tenant" }, { h: "For" }, { h: "Total", num: true }, { h: "Status" }, { h: "Action" }]}
          rows={rows.map(({ t, b }) => [
            <Link key="b" className="text-fg-link underline" href={`/properties/${t.propertyId}/tenancies/${t.id}/bills/${b.id}`}>{b.number ?? `${monthName(b.period)} bill`}</Link>,
            tenantLink(t),
            monthName(b.period),
            money(b.total),
            <StatusChip key="s" tone={billTone(b.status)}>{billWords(b.status)}</StatusChip>,
            <Link key="a" className="text-fg-link underline" href={`/properties/${t.propertyId}/tenancies/${t.id}/bills/${b.id}`}>
              Open<span className="sr-only"> {monthName(b.period)} bill for {t.tenant.name}</span>
            </Link>,
          ])}
          empty="No tenant bills yet. Make one for a tenant below."
        />
        <NewTenantBill tenancies={p.tenancies.filter(live).map((t) => ({ value: t.id, label: `${t.tenant.name} (${where(t, p)})` }))} />
      </div>
    );
  });
}

export async function RepairsScreen() {
  return withPortfolio((p) => (
    <div className="space-y-4">
      <PageHeader title="Repairs" description="Issues across all your properties, who pays and where they stand." actions={<LinkButton href="/properties" primary>Record a repair</LinkButton>} />
      <ProtoTable
        caption="Repairs"
        columns={[{ h: "Issue" }, { h: "Where" }, { h: "Priority" }, { h: "Who pays" }, { h: "Status" }]}
        rows={p.tickets.map((k) => [k.issue, <Link key="w" className="text-fg-link underline" href={`/properties/${k.propertyId}/tickets`}>{k.propertyName}</Link>, k.priority, k.cost_bearer, <StatusChip key="s" tone={k.status === "done" ? "success" : k.status === "open" ? "warning" : "info"}>{ticketStatusWords(k.status)}</StatusChip>])}
        empty="No repairs recorded."
      />
    </div>
  ));
}

export function AppliancesScreen() {
  return (
    <div className="space-y-4">
      <PageHeader title="Appliances" description="Appliances kept with their property: service, warranty and AMC." />
      <NotAvailableYet>Appliance logs are not stored yet. Appliances you own are kept as assets, with their warranty and cover.</NotAvailableYet>
      <div className="flex gap-2">
        <LinkButton href="/assets">See assets</LinkButton>
        <LinkButton href="/warranties">See warranties</LinkButton>
      </div>
    </div>
  );
}

export async function PropertyCardsList() {
  return withPortfolio((p) => (
    <ul className="grid gap-3 sm:grid-cols-2">
      {p.properties.map((x) => (
        <li key={x.id}>
          <Link href={`/properties/${x.id}`} className="block space-y-1 rounded-card border border-line-subtle bg-surface p-4 hover:bg-surface-sunken">
            <span className="block text-base font-semibold">{x.name}</span>
            <span className="block text-sm text-fg-secondary">{usageWords(x.use)} · {occupancyWords(x.occupancy)}</span>
          </Link>
        </li>
      ))}
    </ul>
  ));
}
