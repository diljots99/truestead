import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import { RecordRepair, TicketButton } from "@/components/properties/RepairActions";
import { PropertyRecord } from "@/components/properties/PropertyRecord";
import { SharedBillCalculator } from "@/components/properties/SharedBillCalculator";
import { receiptsTable, rentChip } from "@/components/properties/TenancyScreens";
import { UtilitiesPanel } from "@/components/properties/UtilitiesPanel";
import { Alert } from "@/components/ui/Alert";
import {
  ActionList,
  BackLink,
  LinkButton,
  NotAvailableYet,
  PageHeader,
  ProtoCard,
  ProtoTable,
  StatGrid,
  StatusChip,
  SubTabs,
} from "@/components/ui/Page";
import { serverGet } from "@/lib/bff";
import { displayDate } from "@/lib/dates";
import {
  costKindWords,
  inr,
  propertyTypeWords,
  tenancyStatusWords,
  ticketStatusWords,
  usageWords,
  yieldWords,
  type ManagedProperty,
  type PnlResponse,
  type PropertyDetails,
  type RunningCostRow,
} from "@/lib/properties";
import { loadScope, owed, sumStr, type TenancyView } from "@/lib/propertyPortfolio";

export const PROPERTY_TABS = [
  { id: "overview", label: "Overview" },
  { id: "units", label: "Units and tenants" },
  { id: "rent", label: "Rent" },
  { id: "deposits", label: "Deposits" },
  { id: "utilities", label: "Utilities" },
  { id: "shares", label: "Bill shares" },
  { id: "bills", label: "Bills" },
  { id: "repairs", label: "Repairs" },
  { id: "appliances", label: "Appliances" },
  { id: "pnl", label: "Profit and loss" },
  { id: "record", label: "Record and documents" },
] as const;

interface Person {
  id: string;
  display_name: string;
}
interface ShareSet {
  basis: string;
  shares: { person_id: string; percent: string }[];
}

const money = (a: string | null | undefined) => <Money value={a == null ? null : inr(a)} reason="not recorded" />;
const live = (t: TenancyView) => t.status !== "closed";

/** One property in the new design: eleven sections in the prototype's order. */
export async function PropertyNew({ id, tab }: { id: string; tab: string }) {
  const property = await serverGet<ManagedProperty>(`/properties/${id}`);
  if (!property) {
    return (
      <Alert tone="danger" title="Couldn't load this property">
        Try again in a moment.
      </Alert>
    );
  }
  const current = PROPERTY_TABS.some((t) => t.id === tab) ? tab : "overview";
  const [scope, details, asset, people] = await Promise.all([
    loadScope(property),
    serverGet<PropertyDetails>(`/assets/${property.asset_id}/property`),
    serverGet<{ holders?: { person_id: string; legal_pct: string }[]; current_value?: { value?: { amount: string; currency: string } } }>(`/assets/${property.asset_id}`),
    serverGet<{ results: Person[] }>("/people"),
  ]);
  const names = new Map((people?.results ?? []).map((p) => [p.id, p.display_name]));
  const who = (pid: string) => names.get(pid) ?? "Someone outside your household";
  const lets = scope.tenancies.filter(live);
  const base = `/properties/${id}`;
  const unitName = (uid: string) => scope.units.find((u) => u.id === uid)?.name ?? "A unit";
  const tenantFor = (uid: string) => lets.find((t) => t.unit_id === uid);
  const owedAll = sumStr(scope.tenancies.map(owed));
  const openRepairs = scope.tickets.filter((k) => k.status !== "done" && k.status !== "cancelled");
  const tenantLink = (t: TenancyView) => (
    <Link className="text-fg-link underline" href={`${base}/tenancies/${t.id}`}>
      {t.tenant.name}
    </Link>
  );
  const months = [...new Set(scope.tenancies.flatMap((t) => t.rent.map((r) => r.period)))].sort().slice(-6);

  let body;
  if (current === "units") {
    body = (
      <>
        <ProtoTable
          caption="Units"
          columns={[{ h: "Unit" }, { h: "Type" }, { h: "Asking rent", num: true }, { h: "Tenant" }, { h: "State" }]}
          rows={scope.units.map((u) => {
            const t = tenantFor(u.id);
            return [u.name, u.type, money(u.asking_rent), t ? tenantLink(t) : "–", <StatusChip key="s" tone={t ? "success" : "warning"}>{t ? "Let" : "Vacant"}</StatusChip>];
          })}
          empty="No units: you live here."
        />
        {scope.tenancies.length > 0 ? (
          <ProtoTable
            caption="Current and past tenants"
            columns={[{ h: "Tenant" }, { h: "Unit" }, { h: "From" }, { h: "To" }, { h: "Owed now", num: true }, { h: "Status" }]}
            rows={scope.tenancies.map((t) => [
              tenantLink(t),
              t.unit_name ?? unitName(t.unit_id),
              displayDate(t.start_date),
              t.end_date ? displayDate(t.end_date) : "Open ended",
              money(owed(t)),
              <StatusChip key="s" tone={t.status === "active" ? "success" : "warning"}>{tenancyStatusWords(t.status)}</StatusChip>,
            ])}
          />
        ) : null}
      </>
    );
  } else if (current === "rent") {
    body =
      scope.tenancies.length === 0 ? (
        <p>This property is not let.</p>
      ) : (
        <>
          <ProtoTable
            caption="Rent by month. Open a tenant for the full ledger."
            columns={[{ h: "Tenant" }, ...months.map((m) => ({ h: m })), { h: "Owed now", num: true }]}
            rows={scope.tenancies.map((t) => [
              <span key="t">
                {tenantLink(t)}
                <br />
                <span className="text-fg-secondary">{t.propertyName}, {t.unit_name ?? unitName(t.unit_id)}</span>
              </span>,
              ...months.map((m) => {
                const r = t.rent.find((x) => x.period === m);
                return r ? rentChip(r.status) : "–";
              }),
              money(owed(t)),
            ])}
          />
          <h2 className="text-lg font-semibold">Receipts</h2>
          {receiptsTable(scope.tenancies.flatMap((t) => t.receipts.map((r) => ({ ...r, number: `${r.number} · ${t.tenant.name}` }))))}
        </>
      );
  } else if (current === "deposits") {
    body = (
      <ProtoTable
        caption="Deposits are owed back to the tenant. They are never counted as income."
        columns={[{ h: "Tenant" }, { h: "Unit" }, { h: "Held now", num: true }, { h: "Status" }, { h: "Action" }]}
        rows={scope.tenancies.map((t) => [
          tenantLink(t),
          t.unit_name ?? unitName(t.unit_id),
          money(t.deposit),
          <StatusChip key="s" tone={live(t) ? "success" : "warning"}>{live(t) ? tenancyStatusWords(t.status) : "Moved out"}</StatusChip>,
          <Link key="a" className="text-fg-link underline" href={`${base}/tenancies/${t.id}?tab=deposit`}>
            Details<span className="sr-only"> of {t.tenant.name}&apos;s deposit</span>
          </Link>,
        ])}
        empty="No tenancy, so no deposit."
      />
    );
  } else if (current === "utilities") {
    const floors = scope.meters
      .filter((m) => m.kind === "sub" && m.unit_id)
      .map((m) => ({ meterId: m.id, unit: unitName(m.unit_id!), tenant: tenantFor(m.unit_id!)?.tenant.name ?? null }));
    body = (
      <>
        <ProtoTable
          caption="Meters"
          columns={[{ h: "Meter" }, { h: "Serves" }, { h: "Provider" }]}
          rows={scope.meters.map((m) => [
            `${m.utility} ${m.meter_number ?? m.identifier ?? ""}`,
            m.unit_id ? unitName(m.unit_id) : "Whole property",
            m.provider ?? "Not set",
          ])}
          empty="No meters yet."
        />
        <SharedBillCalculator properties={floors.length ? [{ id, name: property.name, floors }] : []} />
        <UtilitiesPanel propertyId={id} meters={scope.meters} />
      </>
    );
  } else if (current === "shares") {
    const sh = await serverGet<{ income: ShareSet; expense: ShareSet }>(`/properties/${id}/shares`);
    const income = sh?.income;
    const expense = sh?.expense;
    const pids = [...new Set([...(asset?.holders ?? []).map((h) => h.person_id), ...(income?.shares ?? []).map((s) => s.person_id), ...(expense?.shares ?? []).map((s) => s.person_id)])];
    const pct = (set: ShareSet | undefined, pid: string) => {
      const x = set?.shares.find((s) => s.person_id === pid);
      return x ? `${new Decimal(x.percent).toDecimalPlaces(2).toString()}%` : "–";
    };
    body = (
      <>
        <ProtoCard title="Who owns it and who bears what">
          <ProtoTable
            caption="Shares by person"
            columns={[{ h: "Person" }, { h: "Legal ownership", num: true }, { h: "Share of income", num: true }, { h: "Share of expenses", num: true }]}
            rows={pids.map((pid) => {
              const h = asset?.holders?.find((x) => x.person_id === pid);
              return [who(pid), h ? `${new Decimal(h.legal_pct).toDecimalPlaces(2).toString()}%` : "–", pct(income, pid), pct(expense, pid)];
            })}
            empty="No owners recorded."
          />
        </ProtoCard>
        <NotAvailableYet>Splitting each bill between owners, and the net position between owners, need bills linked to a property, which is not stored yet.</NotAvailableYet>
      </>
    );
  } else if (current === "bills") {
    body = (
      <>
        <ProtoTable caption="Bills for this property" columns={[{ h: "Bill" }, { h: "Period" }, { h: "Due" }, { h: "Amount", num: true }, { h: "Status" }]} rows={[]} empty="No bills for this property." />
        <NotAvailableYet>Bills are not linked to a property yet. Your bills are on <Link className="text-fg-link underline" href="/upcoming">To pay</Link>.</NotAvailableYet>
      </>
    );
  } else if (current === "repairs") {
    body = (
      <>
      <ProtoTable
        caption="Repairs"
        columns={[{ h: "Issue" }, { h: "Priority" }, { h: "Who pays" }, { h: "Status" }, { h: "Action" }]}
        rows={scope.tickets.map((k) => [
          k.issue,
          k.priority,
          k.cost_bearer === "tenant" ? "Tenant" : "You",
          <StatusChip key="s" tone={k.status === "done" ? "success" : k.status === "open" ? "warning" : "info"}>{ticketStatusWords(k.status)}</StatusChip>,
          <TicketButton key="a" ticketId={k.id} status={k.status} issue={k.issue} />,
        ])}
        empty="No repairs recorded."
      />
      <RecordRepair properties={[{ value: id, label: property.name }]} />
      </>
    );
  } else if (current === "appliances") {
    body = (
      <>
        <ProtoCard title="Appliances">
          <p>Appliances are kept as assets with their warranty and AMC. Which property an appliance is in is not stored yet, so they are listed together.</p>
          <LinkButton href="/property/appliances">See all appliances</LinkButton>
        </ProtoCard>
      </>
    );
  } else if (current === "pnl") {
    const pnl = await serverGet<PnlResponse>(`/properties/${id}/pnl`);
    body = pnl ? (
      <ProtoCard title={`Profit and loss, ${displayDate(pnl.period.from)} to ${displayDate(pnl.period.to)}`}>
        <ProtoTable
          caption="Income and costs"
          columns={[{ h: "Line" }, { h: "Amount", num: true }]}
          rows={[
            ["Rent received", money(pnl.rental_income)],
            ...Object.entries(pnl.expenses).map(([k, v]) => [k.replace(/_/g, " "), money(new Decimal(v).negated().toFixed(2))]),
            [<b key="n">Net operating income</b>, <b key="v">{money(pnl.noi)}</b>],
            ["Loan interest", money(new Decimal(pnl.loan_interest).negated().toFixed(2))],
            [<b key="a">After interest</b>, <b key="v">{money(pnl.after_interest)}</b>],
          ]}
        />
        <p>
          Yearly yield on value: <b>{yieldWords(pnl.gross_yield)}</b>
        </p>
        <p className="text-sm text-fg-secondary">Calculation from your recorded rent and costs.</p>
      </ProtoCard>
    ) : (
      <p>Not available yet.</p>
    );
  } else if (current === "record") {
    const costs = await serverGet<{ items: RunningCostRow[] }>(`/properties/${id}/running-costs`);
    const owners = (asset?.holders ?? []).map((h) => ({ id: h.person_id, name: who(h.person_id), percent: new Decimal(h.legal_pct).toDecimalPlaces(2).toString() }));
    body = (
      <>
        <PropertyRecord details={details} owners={owners} possession={(details?.possession_person_ids ?? []).map(who)} meters={scope.meters} costs={costs?.items ?? []} />
        <ProtoCard title="Documents">
          <p>Sale deed, tax receipts and rent agreements are kept in <Link className="text-fg-link underline" href="/documents">Records</Link>.</p>
        </ProtoCard>
      </>
    );
  } else {
    const costs = await serverGet<{ items: RunningCostRow[] }>(`/properties/${id}/running-costs`);
    const running = costs?.items ?? [];
    const value = asset?.current_value?.value;
    const needs = [
      ...lets.filter((t) => new Decimal(owed(t)).gt(0)).map((t) => ({ id: `o${t.id}`, text: <>{t.tenant.name} owes {money(owed(t))}</>, action: "Open", href: `${base}/tenancies/${t.id}?tab=rent` })),
      ...openRepairs.filter((k) => k.status === "open").map((k) => ({ id: `k${k.id}`, text: `Repair: ${k.issue}`, action: "Open", href: `${base}?tab=repairs` })),
    ];
    body = (
      <>
        <StatGrid
          items={[
            { title: "Value", value: value ? money(value.amount) : "Unknown", note: value ? undefined : "Add a valuation" },
            { title: "Rent a month", value: lets.length ? "Not stored yet" : "Not let" },
            { title: "Rent overdue", value: money(owedAll), href: `${base}?tab=rent` },
            { title: "Deposits held", value: money(sumStr(scope.tenancies.map((t) => t.deposit))), href: `${base}?tab=deposits` },
            { title: "Bills to pay", value: "Not linked yet", href: `${base}?tab=bills` },
            { title: "Open repairs", value: String(openRepairs.length), href: `${base}?tab=repairs` },
            { title: "Appliances", value: "Not linked yet", href: `${base}?tab=appliances` },
          ]}
        />
        <div className="grid gap-3 md:grid-cols-2">
          <ProtoCard title="Needs you">
            <ActionList rows={needs} emptyText="All caught up" />
          </ProtoCard>
          <ProtoCard title="Running costs">
            {running.length === 0 ? (
              <p>No running costs recorded.</p>
            ) : (
              <ul className="divide-y divide-line-subtle">
                {running.map((c) => (
                  <li key={c.id} className="flex items-center justify-between gap-3 py-2">
                    <span>{costKindWords(c.kind)} <span className="text-fg-secondary">{c.provider}</span></span>
                    {money(c.monthly_amount)}
                  </li>
                ))}
              </ul>
            )}
          </ProtoCard>
        </div>
      </>
    );
  }

  return (
    <div className="space-y-4">
      <BackLink href="/properties">← Properties</BackLink>
      <PageHeader title={property.name} description={`${details ? propertyTypeWords(details.property_type) : "Property"} · ${usageWords(property.use)}`} />
      <SubTabs label="Property sections" current={current} tabs={PROPERTY_TABS.map((t) => ({ ...t, href: t.id === "overview" ? base : `${base}?tab=${t.id}` }))} />
      {body}
    </div>
  );
}
