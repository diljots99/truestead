import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import {
  ActionList,
  BackLink,
  KeyValue,
  LinkButton,
  NotAvailableYet,
  PageHeader,
  ProtoCard,
  ProtoTable,
  StatGrid,
  StatusChip,
  SubTabs,
} from "@/components/ui/Page";
import type { AssetView } from "@/lib/assets";
import { assetsGet } from "@/lib/assetsApi";
import {
  amcOf,
  APPLIANCE_FILTERS,
  type ApplianceFilter,
  applianceAlerts,
  type Badge,
  costOf,
  coverBadge,
  type CoverRow,
  daysUntil,
  type ExpiryRow,
  isHighValue,
  valueOf,
  type ValuationRow,
  vehicleAlerts,
  warrantyOf,
} from "@/lib/assetLogs";
import { displayDate, householdToday } from "@/lib/dates";
import type { ApiMoney } from "@/lib/format/money";

const badge = (b: Badge) => <StatusChip tone={b.tone}>{b.text}</StatusChip>;
const amount = (d: Decimal) => ({ amount: d.toFixed(2), currency: "INR" }) as ApiMoney;
const money = (v: ApiMoney | null | undefined, reason?: string) => <Money value={v ?? null} reason={reason} />;
const sum = (xs: Decimal[]) => xs.reduce((a, b) => a.plus(b), new Decimal(0));
const bought = (a: AssetView) => (a.purchase_date ? displayDate(a.purchase_date) : "Not recorded");
const makeModel = (a: AssetView) => [a.brand, a.model].filter(Boolean).join(" ") || "Not recorded";

const Failed = ({ what }: { what: string }) => (
  <Alert tone="danger" title={`Couldn't load ${what}`}>
    Try again in a moment.
  </Alert>
);

async function loadAll(category: string) {
  const list = await assetsGet<{ items: AssetView[] }>("/assets");
  if (!list) return null;
  return list.items.filter((a) => a.category === category);
}

/* ---------------------------------------------------------------- appliances */

const APPLIANCE_INTRO = "Appliances kept with their property: service, warranty and AMC.";
const NOT_STORED_SERVICES =
  "Services and repairs are not stored yet, so the next service date and what was spent on them are not shown. Warranty and AMC come from the asset's cover.";

export async function AppliancesScreen({ filter }: { filter?: string }) {
  const items = await loadAll("appliance");
  if (!items) return <Failed what="your appliances" />;
  const today = householdToday();
  const withCovers = await Promise.all(
    items.map(async (a) => ({ a, covers: (await assetsGet<{ items: CoverRow[] }>(`/assets/${a.id}/covers`))?.items ?? [] })),
  );
  const own = withCovers.filter((x) => x.a.state !== "closed");
  const attention = withCovers.filter((x) => x.a.state !== "closed" && applianceAlerts(x.covers, today).length > 0);
  const pass: Record<ApplianceFilter, (x: (typeof withCovers)[number]) => boolean> = {
    all: () => true,
    high: (x) => isHighValue(x.a),
    attention: (x) => x.a.state !== "closed" && applianceAlerts(x.covers, today).length > 0,
    warranty: (x) => {
      const w = warrantyOf(x.covers);
      return x.a.state !== "closed" && !!w?.end_date && daysUntil(w.end_date, today) >= 0;
    },
  };
  const f = (APPLIANCE_FILTERS.find((x) => x.id === filter)?.id ?? "all") as ApplianceFilter;
  const shown = withCovers.filter(pass[f]).sort((x, y) => x.a.name.localeCompare(y.a.name));
  const values = own.map((x) => valueOf(x.a));
  const amcFees = sum(withCovers.flatMap((x) => x.covers.filter((c) => c.kind === "amc").map((c) => new Decimal(c.cost?.amount ?? 0))));
  return (
    <div className="space-y-4">
      <PageHeader title="Appliances" description={APPLIANCE_INTRO} actions={<LinkButton href="/assets/new" primary>Add an appliance</LinkButton>} />
      <StatGrid
        items={[
          { title: "Appliances", value: String(own.length), note: `${own.filter((x) => isHighValue(x.a)).length} high value` },
          {
            title: "Value now (estimate)",
            value: money(amount(sum(values.filter((v): v is Decimal => v !== null)))),
            note: values.some((v) => v === null) ? `${values.filter((v) => v === null).length} without a value` : "Cost less age, or the value you entered",
          },
          { title: "Spent on AMC", value: money(amount(amcFees)), note: "Fees on record" },
          { title: "Need attention", value: String(attention.length), note: attention.length ? "Cover ending" : "All in order" },
        ]}
      />
      <SubTabs
        label="Filter appliances"
        current={f}
        tabs={APPLIANCE_FILTERS.map((x) => ({
          id: x.id,
          label: `${x.label} (${withCovers.filter(pass[x.id]).length})`,
          href: x.id === "all" ? "/property/appliances" : `/property/appliances?f=${x.id}`,
        }))}
      />
      {shown.length === 0 ? (
        <ProtoCard title="Nothing matches">
          <p>{items.length === 0 ? "No appliances yet. Add one as an asset with the category Appliance." : "No appliance fits this filter."}</p>
        </ProtoCard>
      ) : (
        <ProtoTable
          caption="Appliances"
          columns={[{ h: "Appliance" }, { h: "Where" }, { h: "Cost", num: true }, { h: "Value now", num: true }, { h: "Warranty" }, { h: "AMC" }, { h: "Next service" }]}
          rows={shown.map(({ a, covers }) => {
            const sold = a.state === "closed";
            const w = warrantyOf(covers);
            const c = amcOf(covers);
            return [
              <span key="n">
                <Link className="text-fg-link underline" href={`/property/appliances/${a.id}`}>{a.name}</Link>
                {isHighValue(a) ? <> <StatusChip tone="info">High value</StatusChip></> : null}
                {sold ? <> <StatusChip>Sold</StatusChip></> : null}
              </span>,
              "Not recorded",
              money(a.cost),
              money(a.current_value.value ?? null, "no valuation yet"),
              sold ? "–" : badge(coverBadge(w?.end_date, today)),
              sold ? "–" : c ? badge(coverBadge(c.end_date, today, 30, "warning")) : <StatusChip key="m">No AMC</StatusChip>,
              sold ? "–" : "Not stored yet",
            ];
          })}
        />
      )}
      {f === "all" && attention.length > 0 ? (
        <ProtoCard title="Needs you">
          <ActionList
            emptyText="All in order"
            rows={attention.map(({ a, covers }) => ({
              id: a.id,
              text: (
                <span>
                  {a.name}
                  <br />
                  <span className="text-fg-secondary">{applianceAlerts(covers, today).join(" · ")}</span>
                </span>
              ),
              action: "Open",
              href: `/property/appliances/${a.id}?tab=cover`,
            }))}
          />
        </ProtoCard>
      ) : null}
      <NotAvailableYet>{NOT_STORED_SERVICES} Which property an appliance is in is not stored yet either.</NotAvailableYet>
    </div>
  );
}

const APPLIANCE_TABS = [
  { id: "summary", label: "Summary" },
  { id: "services", label: "Services and repairs" },
  { id: "cover", label: "Warranty and AMC" },
  { id: "cost", label: "Cost of ownership" },
] as const;

export async function ApplianceDetail({ id, tab }: { id: string; tab: string }) {
  const a = await assetsGet<AssetView>(`/assets/${id}`);
  if (!a || a.category !== "appliance") {
    return (
      <div className="space-y-4">
        <BackLink href="/property/appliances">← Appliances</BackLink>
        <PageHeader title="Appliance not found" />
        <p>This appliance is not here. It may have been removed, or the link is old.</p>
      </div>
    );
  }
  const today = householdToday();
  const covers = (await assetsGet<{ items: CoverRow[] }>(`/assets/${id}/covers`))?.items ?? [];
  const current = APPLIANCE_TABS.some((t) => t.id === tab) ? tab : "summary";
  const base = `/property/appliances/${id}`;
  const sold = a.state === "closed";
  const alerts = sold ? [] : applianceAlerts(covers, today);
  const w = warrantyOf(covers);
  const c = amcOf(covers);
  const cost = costOf(a);
  const value = valueOf(a);
  const amcFees = sum(covers.filter((x) => x.kind === "amc").map((x) => new Decimal(x.cost?.amount ?? 0)));
  const total = (cost ?? new Decimal(0)).plus(amcFees);
  const net = value ? total.minus(value) : null;
  const months = a.purchase_date ? Math.max(1, Math.round(daysUntil(today, a.purchase_date) / 30.44)) : null;
  return (
    <div className="space-y-4">
      <BackLink href="/property/appliances">← Appliances</BackLink>
      <PageHeader title={a.name} description={`${makeModel(a)}${isHighValue(a) ? " · high value" : ""}${sold ? " · sold or scrapped" : ""}`} />
      {alerts.length ? (
        <Alert tone="warning" title="Needs you">
          <ul className="list-disc pl-5">{alerts.map((x) => <li key={x}>{x}</li>)}</ul>
        </Alert>
      ) : null}
      <SubTabs label="Appliance sections" current={current} tabs={APPLIANCE_TABS.map((t) => ({ ...t, href: t.id === "summary" ? base : `${base}?tab=${t.id}` }))} />
      {current === "services" ? (
        <>
          <ProtoCard title="Service schedule">
            <KeyValue rows={[["Serviced every", "Not stored yet"], ["Last service", "Not stored yet"], ["Next service", "Not stored yet"]]} />
            {c?.visits ? <p>AMC visits used: {c.visits.used}{c.visits.included !== null ? ` of ${c.visits.included}` : ""}.</p> : null}
          </ProtoCard>
          <ProtoTable
            caption="Every service, repair and part"
            columns={[{ h: "Date" }, { h: "What" }, { h: "Who did it" }, { h: "Cost", num: true }, { h: "Billed to" }, { h: "Paid by" }, { h: "Note" }]}
            rows={[]}
            empty="Nothing recorded yet."
          />
          <NotAvailableYet>{NOT_STORED_SERVICES}</NotAvailableYet>
        </>
      ) : current === "cover" ? (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            <ProtoCard title="Warranty">
              <KeyValue rows={[["Ends", w?.end_date ? displayDate(w.end_date) : "No warranty recorded"], ["State", badge(coverBadge(w?.end_date, today))], ["Provider", w?.provider ?? "Not recorded"]]} />
            </ProtoCard>
            <ProtoCard title="Annual maintenance contract (AMC)">
              {c ? (
                <KeyValue
                  rows={[
                    ["Provider", c.provider ?? "Not recorded"],
                    ["From", displayDate(c.start_date)],
                    ["To", c.end_date ? displayDate(c.end_date) : "Open ended"],
                    ["Fee", money(c.cost)],
                    ["State", badge(coverBadge(c.end_date, today, 30, "warning"))],
                  ]}
                />
              ) : (
                <p>No AMC. Add one if the maker&apos;s warranty has ended.</p>
              )}
            </ProtoCard>
          </div>
          {covers.length > 0 ? (
            <ProtoTable
              caption="All covers"
              columns={[{ h: "Kind" }, { h: "Provider" }, { h: "From" }, { h: "To" }, { h: "Fee", num: true }]}
              rows={[...covers].sort((x, y) => y.start_date.localeCompare(x.start_date)).map((x) => [
                x.kind === "amc" ? "AMC" : x.kind === "extended_warranty" ? "Extended warranty" : "Warranty",
                x.provider ?? "Not recorded",
                displayDate(x.start_date),
                x.end_date ? displayDate(x.end_date) : "Open ended",
                money(x.cost),
              ])}
            />
          ) : null}
          <p className="text-sm text-fg-secondary">
            Add or renew a cover on the <Link className="text-fg-link underline" href={`/assets/${id}`}>asset page</Link>. Reminders for end dates use your reminder days in Settings.
          </p>
        </>
      ) : current === "cost" ? (
        <>
          <StatGrid
            items={[
              { title: "Spent in total", value: money(amount(total)), note: "Purchase and AMC fees" },
              { title: "Net cost so far", value: net ? money(amount(net)) : "Unknown", note: sold ? "After what you got for it" : "After its value now" },
              { title: "Per month owned", value: net && months ? money(amount(net.div(months))) : "Unknown", note: months ? `over ${months} months` : "No purchase date" },
            ]}
          />
          <ProtoTable
            caption="Cost of ownership (total cost of ownership, or TCO)"
            columns={[{ h: "Line" }, { h: "Amount", num: true }]}
            rows={[
              ["Purchase price", money(a.cost)],
              ["AMC fees", money(amount(amcFees))],
              [<b key="t">Total spent</b>, <b key="v">{money(amount(total))}</b>],
              [sold ? "Less: what you got for it" : "Less: value now (estimate)", value ? money(amount(value.negated())) : "Unknown"],
              [<b key="n">Net cost of owning it so far</b>, <b key="v">{net ? money(amount(net)) : "Unknown"}</b>],
            ]}
          />
          <NotAvailableYet>Services, repairs and parts are not stored yet, so they are not in these totals. Electricity used by the appliance is not included either: it comes from the whole meter.</NotAvailableYet>
        </>
      ) : (
        <>
          <StatGrid
            items={[
              { title: "Value now (estimate)", value: money(a.current_value.value ?? null, "no valuation yet"), note: a.current_value.label },
              { title: "Cost", value: money(a.cost), note: `Bought ${bought(a)}` },
              { title: "Spent since buying", value: money(amount(amcFees)), note: "AMC fees on record" },
            ]}
          />
          <div className="grid gap-3 md:grid-cols-2">
            <ProtoCard title="Details">
              <KeyValue
                rows={[
                  ["Kind", "Appliance"],
                  ["Brand and model", makeModel(a)],
                  ["Serial number", a.serial_last4 ? `Ends ${a.serial_last4}` : "Not recorded"],
                  ["Bought on", bought(a)],
                  ["State", <StatusChip key="s" tone={sold ? "neutral" : "success"}>{sold ? "Sold or scrapped" : "In use"}</StatusChip>],
                ]}
              />
            </ProtoCard>
            <ProtoCard title="Cover and service">
              <KeyValue rows={[["Warranty", badge(coverBadge(w?.end_date, today))], ["AMC", c ? badge(coverBadge(c.end_date, today, 30, "warning")) : <StatusChip key="n">No AMC</StatusChip>], ["Next service", "Not stored yet"]]} />
            </ProtoCard>
          </div>
          <ProtoCard title="Documents">
            <p>Invoices, warranty cards and manuals are kept in <Link className="text-fg-link underline" href="/documents">Records</Link>.</p>
          </ProtoCard>
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ vehicles */

const VEHICLE_TABS = [
  { id: "summary", label: "Summary" },
  { id: "fuel", label: "Fuel" },
  { id: "service", label: "Service and repairs" },
  { id: "value", label: "Value" },
  { id: "papers", label: "Insurance and papers" },
  { id: "cost", label: "Cost of ownership" },
] as const;

const NOT_STORED_VEHICLE =
  "Fill-ups, services and repairs are not stored yet, and neither is the odometer reading, so mileage, fuel cost per km and running costs are not shown.";

const expiryOf = (rows: ExpiryRow[], kind: string) => rows.filter((e) => e.kind === kind).sort((a, b) => b.due_date.localeCompare(a.due_date))[0];
const expiryBadge = (e: ExpiryRow | undefined, today: string) => badge(coverBadge(e?.due_date, today, 30, "danger"));

export async function VehiclesScreen() {
  const items = await loadAll("vehicle");
  if (!items) return <Failed what="your vehicles" />;
  const today = householdToday();
  const rows = await Promise.all(
    items.map(async (a) => ({ a, expiries: (await assetsGet<{ items: ExpiryRow[] }>(`/assets/${a.id}/expiries`))?.items ?? [] })),
  );
  const own = rows.filter((x) => x.a.state !== "closed");
  const attention = own.filter((x) => vehicleAlerts(x.expiries).length > 0);
  const values = own.map((x) => valueOf(x.a));
  return (
    <div className="space-y-4">
      <PageHeader title="Vehicles" description="Cars and two-wheelers you own: fuel, regular service, repairs and current value." actions={<LinkButton href="/assets/new" primary>Add a vehicle</LinkButton>} />
      <StatGrid
        items={[
          { title: "Vehicles", value: String(own.length) },
          { title: "Value now", value: money(amount(sum(values.filter((v): v is Decimal => v !== null)))), note: values.some((v) => v === null) ? `${values.filter((v) => v === null).length} without a value` : "Latest valuation of each" },
          { title: "Running cost this year", value: "Not stored yet", note: "Fuel, service and repairs" },
          { title: "Need attention", value: String(attention.length), note: attention.length ? "Insurance or certificate" : "All in order" },
        ]}
      />
      <ProtoTable
        caption="Vehicles"
        columns={[{ h: "Vehicle" }, { h: "Kind" }, { h: "Odometer", num: true }, { h: "Value now", num: true }, { h: "Insurance" }, { h: "Pollution certificate" }, { h: "Next regular service" }]}
        rows={rows.map(({ a, expiries }) => {
          const sold = a.state === "closed";
          return [
            <span key="n">
              <Link className="text-fg-link underline" href={`/assets/vehicles/${a.id}`}>{a.name}</Link>
              <br />
              <span className="text-fg-secondary">{makeModel(a)}</span>
            </span>,
            "Vehicle",
            "Not recorded",
            sold ? "Sold" : money(a.current_value.value ?? null, "no valuation yet"),
            sold ? "–" : expiryBadge(expiryOf(expiries, "insurance"), today),
            sold ? "–" : expiryBadge(expiryOf(expiries, "pollution"), today),
            sold ? "–" : "Not stored yet",
          ];
        })}
        empty="No vehicles yet. Add one as an asset with the category Vehicle."
      />
      {attention.length > 0 ? (
        <ProtoCard title="Needs you">
          <ActionList
            emptyText="All in order"
            rows={attention.map(({ a, expiries }) => ({
              id: a.id,
              text: (
                <span>
                  {a.name}
                  <br />
                  <span className="text-fg-secondary">{vehicleAlerts(expiries).join(" · ")}</span>
                </span>
              ),
              action: "Open",
              href: `/assets/vehicles/${a.id}?tab=papers`,
            }))}
          />
        </ProtoCard>
      ) : null}
      <NotAvailableYet>{NOT_STORED_VEHICLE}</NotAvailableYet>
    </div>
  );
}

export async function VehicleDetail({ id, tab }: { id: string; tab: string }) {
  const a = await assetsGet<AssetView>(`/assets/${id}`);
  if (!a || a.category !== "vehicle") {
    return (
      <div className="space-y-4">
        <BackLink href="/assets/vehicles">← Vehicles</BackLink>
        <PageHeader title="Vehicle not found" />
        <p>This vehicle is not here. It may have been removed, or the link is old.</p>
      </div>
    );
  }
  const today = householdToday();
  const [expiries, vals] = await Promise.all([
    assetsGet<{ items: ExpiryRow[] }>(`/assets/${id}/expiries`),
    assetsGet<{ items: ValuationRow[] }>(`/assets/${id}/valuations`),
  ]);
  const papers = expiries?.items ?? [];
  const history = [...(vals?.items ?? [])].sort((x, y) => y.value_date.localeCompare(x.value_date));
  const current = VEHICLE_TABS.some((t) => t.id === tab) ? tab : "summary";
  const base = `/assets/vehicles/${id}`;
  const sold = a.state === "closed";
  const alerts = sold ? [] : vehicleAlerts(papers);
  const cost = costOf(a);
  const value = sold ? new Decimal(0) : valueOf(a);
  const lost = cost && value ? cost.minus(value) : null;
  const years = a.purchase_date ? Math.max(0.1, daysUntil(today, a.purchase_date) / 365.25) : null;
  const months = a.purchase_date ? Math.max(1, Math.round(daysUntil(today, a.purchase_date) / 30.44)) : null;
  const ins = expiryOf(papers, "insurance");
  const puc = expiryOf(papers, "pollution");
  return (
    <div className="space-y-4">
      <BackLink href="/assets/vehicles">← Vehicles</BackLink>
      <PageHeader title={a.name} description={`${makeModel(a)}${sold ? " · sold" : ""}`} />
      {alerts.length ? (
        <Alert tone="warning" title="Needs you">
          <ul className="list-disc pl-5">{alerts.map((x) => <li key={x}>{x}</li>)}</ul>
        </Alert>
      ) : null}
      <SubTabs label="Vehicle sections" current={current} tabs={VEHICLE_TABS.map((t) => ({ ...t, href: t.id === "summary" ? base : `${base}?tab=${t.id}` }))} />
      {current === "fuel" ? (
        <>
          <StatGrid
            items={[
              { title: "Average mileage", value: "Needs two fill-ups", note: "Full tank to full tank" },
              { title: "Fuel cost per km", value: "–", note: "From the fill-ups logged" },
              { title: "Spent on fuel", value: "–", note: "0 fill-ups logged" },
              { title: "Last fill-up", value: "–" },
            ]}
          />
          <ProtoTable
            caption="Fill-ups, newest first"
            columns={[{ h: "Date" }, { h: "Odometer", num: true }, { h: "Distance", num: true }, { h: "Litres", num: true }, { h: "Price each", num: true }, { h: "Cost", num: true }, { h: "Km per litre", num: true }, { h: "Paid by" }]}
            rows={[]}
            empty="No fill-ups yet."
          />
          <NotAvailableYet>Fill-ups are not stored yet, so none can be added here. Fuel paid by card appears in Transactions under Transport.</NotAvailableYet>
        </>
      ) : current === "service" ? (
        <>
          <ProtoCard title="Regular service">
            <KeyValue rows={[["Rule", "Not stored yet"], ["Last", "None recorded"], ["Next", "Not stored yet"]]} />
          </ProtoCard>
          <ProtoTable
            caption="Service, repairs and maintenance"
            columns={[{ h: "Date" }, { h: "Odometer", num: true }, { h: "What" }, { h: "Workshop" }, { h: "Cost", num: true }, { h: "Paid by" }, { h: "Note" }]}
            rows={[]}
            empty="Nothing recorded yet."
          />
          <NotAvailableYet>{NOT_STORED_VEHICLE}</NotAvailableYet>
        </>
      ) : current === "value" ? (
        <>
          <StatGrid
            items={[
              { title: "Value now", value: sold ? "Sold" : money(a.current_value.value ?? null, "no valuation yet"), note: history[0] ? `${history[0].source || history[0].method}, ${displayDate(history[0].value_date)}` : undefined },
              { title: "Bought for", value: money(a.cost), note: a.purchase_date ? displayDate(a.purchase_date) : undefined },
              { title: "Lost in value", value: lost ? money(amount(lost)) : "Unknown", note: lost && cost && cost.gt(0) ? `${lost.div(cost).times(100).toFixed(0)}% of the price` : undefined },
              { title: "Per year", value: lost && years ? money(amount(lost.div(years))) : "Unknown", note: "Average loss in value" },
            ]}
          />
          <ProtoTable
            caption="Value history"
            columns={[{ h: "Date" }, { h: "Value", num: true }, { h: "Source" }]}
            rows={history.map((v) => [displayDate(v.value_date), money(v.value), v.source || v.method])}
            empty="No valuations yet."
          />
          <p className="text-sm text-fg-secondary">
            The latest valuation counts in net worth. Add one on the <Link className="text-fg-link underline" href={`/assets/${id}`}>asset page</Link>.
          </p>
        </>
      ) : current === "papers" ? (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            <ProtoCard title="Insurance">
              <KeyValue rows={[["Valid until", expiryBadge(ins, today)]]} />
              <LinkButton href="/insurance">Open policies</LinkButton>
            </ProtoCard>
            <ProtoCard title="Pollution certificate">
              <KeyValue rows={[["Valid until", expiryBadge(puc, today)]]} />
            </ProtoCard>
          </div>
          <ProtoCard title="Registration and documents">
            <KeyValue rows={[["Make and model", makeModel(a)], ["Bought", bought(a)], ["Documents", <Link key="d" className="text-fg-link underline" href="/documents">Open Records</Link>]]} />
          </ProtoCard>
          <p className="text-sm text-fg-secondary">Record a renewed paper on the <Link className="text-fg-link underline" href={`/assets/${id}`}>asset page</Link>.</p>
        </>
      ) : current === "cost" ? (
        <>
          <StatGrid
            items={[
              { title: "Total cost of ownership", value: lost ? money(amount(lost)) : "Unknown", note: "Lost value only, until fuel and service are stored" },
              { title: "Per month owned", value: lost && months ? money(amount(lost.div(months))) : "Unknown", note: months ? `over ${months} months` : undefined },
              { title: "Fuel per km", value: "–", note: "From fill-ups logged" },
            ]}
          />
          <ProtoTable
            caption="Cost of ownership (total cost of ownership, or TCO)"
            columns={[{ h: "Line" }, { h: "Amount", num: true }]}
            rows={[
              ["Lost value (price paid less value now)", lost ? money(amount(lost)) : "Unknown"],
              ["Fuel", "Not stored yet"],
              ["Regular service, repairs and tyres", "Not stored yet"],
              ["Insurance, certificates, parking and tolls", "Not stored yet"],
              [<b key="t">Total cost of ownership</b>, <b key="v">{lost ? money(amount(lost)) : "Unknown"}</b>],
            ]}
          />
          <p className="text-sm text-fg-secondary">Only what is stored is counted.</p>
        </>
      ) : (
        <>
          <StatGrid
            items={[
              { title: "Value now", value: sold ? "Sold" : money(a.current_value.value ?? null, "no valuation yet"), note: "Counted in net worth" },
              { title: "Odometer", value: "Not recorded" },
              { title: "Average mileage", value: "–" },
              { title: "Running cost this year", value: "Not stored yet", note: "Fuel, service, insurance, other" },
            ]}
          />
          <div className="grid gap-3 md:grid-cols-2">
            <ProtoCard title="Details">
              <KeyValue rows={[["Make and model", makeModel(a)], ["Bought", bought(a)], ["Cost", money(a.cost)]]} />
            </ProtoCard>
            <ProtoCard title="Cover and service">
              <KeyValue rows={[["Insurance", expiryBadge(ins, today)], ["Pollution certificate", expiryBadge(puc, today)], ["Next regular service", "Not stored yet"]]} />
            </ProtoCard>
          </div>
        </>
      )}
    </div>
  );
}
