import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import { DepositPanel } from "@/components/properties/DepositPanel";
import { LateFeeForm } from "@/components/properties/LateFeeForm";
import { MoveOutSettlement } from "@/components/properties/MoveOutSettlement";
import { ReceiptForm } from "@/components/properties/ReceiptForm";
import { BillButtons, NewTenantBill } from "@/components/properties/TenantBillActions";
import { Alert } from "@/components/ui/Alert";
import {
  BackLink,
  KeyValue,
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
import { inr, outstanding, rentStatusWords, tenancyStatusWords, type RentRow, type TenancyRow, type TicketRow } from "@/lib/properties";

export const TENANCY_TABS = [
  { id: "summary", label: "Summary" },
  { id: "rent", label: "Rent ledger" },
  { id: "bills", label: "Tenant bills" },
  { id: "deposit", label: "Deposit and move-out" },
  { id: "tenantview", label: "What the tenant sees" },
] as const;

export interface TenantBill {
  id: string;
  number: string | null;
  status: string;
  period: string;
  total: string;
  lines: { kind: string; amount: string; description: string; computation?: unknown }[];
}
export interface RentReceipt {
  document_id: string;
  number: string;
  from: string;
  to: string;
  amount: string;
}
interface RentResponse {
  items: RentRow[];
  arrears: Record<string, string>;
  advance_held: string;
}

const money = (a: string) => <Money value={inr(a)} />;
const TONE = { received: "success", paid_in_advance: "success", partly_received: "danger", overdue: "danger", expected: "info", waived: "neutral" } as const;
export const rentChip = (status: string) => (
  <StatusChip tone={TONE[status as keyof typeof TONE] ?? "neutral"}>{rentStatusWords(status)}</StatusChip>
);
export const billTone = (s: string) => (s === "issued" ? "success" : s === "draft" ? "warning" : "neutral");
export const billWords = (s: string) => (s === "issued" ? "Issued" : s === "draft" ? "Draft" : s === "void" ? "Voided" : s);
const daysLate = (due: string) => Math.max(0, Math.floor((Date.now() - new Date(due).getTime()) / 864e5));
const monthName = (period: string) => new Date(period).toLocaleString("en-IN", { month: "long", year: "numeric" });
const TICKET_TONE = { done: "success", open: "warning" } as const;

export function receiptsTable(receipts: RentReceipt[], empty = "No receipts yet.") {
  return (
    <ProtoTable
      caption="Rent receipts made for this tenant"
      columns={[{ h: "Receipt" }, { h: "For the months" }, { h: "Rent received", num: true }, { h: "Document" }]}
      rows={receipts.map((r) => [
        r.number,
        `${displayDate(r.from)} to ${displayDate(r.to)}`,
        money(r.amount),
        <Link key="d" className="text-fg-link underline" href={`/documents/${r.document_id}`}>
          Open<span className="sr-only"> receipt {r.number}</span>
        </Link>,
      ])}
      empty={empty}
    />
  );
}

/** One tenancy in the new design: summary, rent ledger, tenant bills, deposit and move-out, tenant view. */
export async function TenancyNew({ propertyId, tenancyId, tab }: { propertyId: string; tenancyId: string; tab: string }) {
  const [tenancy, rent, deposit, bills, receipts, tickets] = await Promise.all([
    serverGet<TenancyRow>(`/tenancies/${tenancyId}`),
    serverGet<RentResponse>(`/tenancies/${tenancyId}/rent`),
    serverGet<{ held: string }>(`/tenancies/${tenancyId}/deposit`),
    serverGet<{ items: TenantBill[] }>(`/tenancies/${tenancyId}/bills`),
    serverGet<RentReceipt[]>(`/tenancies/${tenancyId}/rent-receipts`),
    serverGet<{ items: TicketRow[] }>(`/properties/${propertyId}/tickets`),
  ]);
  if (!tenancy || !rent) {
    return (
      <Alert tone="danger" title="Couldn't load this tenancy">
        Try again in a moment.
      </Alert>
    );
  }
  const current = TENANCY_TABS.some((t) => t.id === tab) ? tab : "summary";
  const base = `/properties/${propertyId}/tenancies/${tenancyId}`;
  const held = deposit?.held ?? "0";
  const owedNow = rent.items
    .filter((r) => (r.status === "overdue" || r.status === "partly_received") && daysLate(r.due_date) > 0)
    .reduce((s, r) => s.plus(outstanding(r)), new Decimal(0))
    .toFixed(2);
  const live = tenancy.status !== "closed";
  const open = rent.items.filter((r) => new Decimal(outstanding(r)).gt(0) && r.status !== "waived" && r.status !== "received");
  return (
    <div className="space-y-4">
      <BackLink href="/property/tenants">← Tenants</BackLink>
      <PageHeader
        title={tenancy.tenant.name}
        description={`${tenancy.unit_name ?? "Unit"} · ${tenancyStatusWords(tenancy.status)}`}
      />
      <SubTabs
        label="Tenancy sections"
        current={current}
        tabs={TENANCY_TABS.map((t) => ({ ...t, href: t.id === "summary" ? base : `${base}?tab=${t.id}` }))}
      />
      {current === "rent" ? (
        <>
          <ProtoTable
            caption="Each charge and what has been received"
            columns={[{ h: "Charge" }, { h: "Due" }, { h: "Charged", num: true }, { h: "Received", num: true }, { h: "Still owed", num: true }, { h: "Days late", num: true }, { h: "Status" }]}
            rows={[...rent.items]
              .sort((a, b) => b.due_date.localeCompare(a.due_date))
              .map((r) => {
                const left = outstanding(r);
                const late = new Decimal(left).gt(0) ? daysLate(r.due_date) : 0;
                return [`Rent ${monthName(r.period)}`, displayDate(r.due_date), money(r.amount), money(r.received), money(left), late > 0 ? String(late) : "–", rentChip(r.status)];
              })}
            empty="No rent charges yet."
          />
          <NotAvailableYet>Waiving a single charge is not available yet. The ledger above is read from the rent records.</NotAvailableYet>
          <h2 className="text-lg font-semibold">Receipts</h2>
          {receiptsTable(receipts ?? [])}
          <ProtoCard title="Make a rent receipt">
            <ReceiptForm tenancyId={tenancyId} />
          </ProtoCard>
          <ProtoCard title="Late fee rule">
            <LateFeeForm tenancyId={tenancyId} />
          </ProtoCard>
        </>
      ) : current === "bills" ? (
        <>
          <ProtoTable
            caption="One bill to the tenant for rent, utilities and repayments"
            columns={[{ h: "Bill" }, { h: "For" }, { h: "Total", num: true }, { h: "Status" }, { h: "Action" }]}
            rows={(bills?.items ?? []).map((b) => [
              b.number ?? `${monthName(b.period)} bill`,
              monthName(b.period),
              money(b.total),
              <StatusChip key="s" tone={billTone(b.status)}>{billWords(b.status)}</StatusChip>,
              <Link key="a" className="text-fg-link underline" href={`${base}/bills/${b.id}`}>
                Open<span className="sr-only"> {monthName(b.period)} bill for {tenancy.tenant.name}</span>
              </Link>,
            ])}
            empty="No bills yet."
          />
          {live ? <NewTenantBill tenancyId={tenancyId} /> : null}
        </>
      ) : current === "deposit" ? (
        <>
          <StatGrid
            items={[
              { title: "Held now", value: money(held), note: "Owed back to the tenant" },
              { title: "Rent and charges owed", value: money(owedNow) },
              { title: "Advance rent held", value: money(rent.advance_held ?? "0") },
            ]}
          />
          <div className="grid gap-3 md:grid-cols-2">
            <ProtoCard title="Deposit history">
              <NotAvailableYet>The list of every deposit movement is not stored yet; only the amount held is. Record a deposit below and the held figure updates.</NotAvailableYet>
              {live ? <DepositPanel tenancyId={tenancyId} held={held} /> : null}
            </ProtoCard>
            {live ? (
              <MoveOutSettlement tenancyId={tenancyId} held={held} owed={owedNow} />
            ) : (
              <ProtoCard title="Moved out">
                <p>
                  This tenancy has ended. Any refund is listed under <Link className="text-fg-link underline" href="/upcoming">Bills to pay</Link>.
                </p>
              </ProtoCard>
            )}
          </div>
        </>
      ) : current === "tenantview" ? (
        <>
          <Alert tone="info" title="This is the page a tenant opens with their own sign-in.">
            They see only their tenancy. The tenant sign-in is not available yet, so this is a preview of what it will show.
          </Alert>
          <div className="grid gap-3 md:grid-cols-2">
            <ProtoCard title="You owe">
              <p className="text-2xl font-semibold tabular">{money(open.reduce((s, r) => s.plus(outstanding(r)), new Decimal(0)).toFixed(2))}</p>
              <ProtoTable
                caption="Open charges"
                columns={[{ h: "Charge" }, { h: "Due" }, { h: "Amount", num: true }]}
                rows={open.map((r) => [`Rent ${monthName(r.period)}`, displayDate(r.due_date), money(outstanding(r))])}
                empty="Nothing due."
              />
            </ProtoCard>
            <ProtoCard title="How to pay">
              <KeyValue rows={[["UPI", "Shown masked to you here"], ["Bank transfer", "Shown to you here"], ["Reference", tenancy.unit_name ?? "Your unit name"]]} />
            </ProtoCard>
            <ProtoCard title="Your deposit">
              <p className="text-2xl font-semibold tabular">{money(held)}</p>
            </ProtoCard>
            <ProtoCard title="Ask for a repair">
              <p>Describe the problem; the owner sees it under Repairs.</p>
            </ProtoCard>
          </div>
        </>
      ) : (
        <>
          <StatGrid
            items={[
              { title: "Owed now", value: money(owedNow) },
              { title: "Deposit held", value: money(held), note: "Owed back to the tenant" },
              { title: "Advance rent held", value: money(rent.advance_held ?? "0") },
            ]}
          />
          <div className="grid gap-3 md:grid-cols-2">
            <ProtoCard title="Tenant">
              <KeyValue
                rows={[
                  ["Name", tenancy.tenant.name],
                  ["Phone", tenancy.tenant.phone ?? "Not recorded"],
                  ["Identity", tenancy.tenant.id_number ? "On file" : "Not recorded"],
                ]}
              />
            </ProtoCard>
            <ProtoCard title="Agreement">
              <KeyValue
                rows={[
                  ["Where", <Link key="w" className="text-fg-link underline" href={`/properties/${propertyId}`}>{tenancy.unit_name ?? "The unit"}</Link>],
                  ["From", displayDate(tenancy.start_date)],
                  ["To", tenancy.end_date ? displayDate(tenancy.end_date) : "Open ended"],
                ]}
              />
              <NotAvailableYet>Rent amount and due day, increase, lock-in, notice and what is included are not stored yet.</NotAvailableYet>
            </ProtoCard>
          </div>
          <h2 className="text-lg font-semibold">Repairs for this property</h2>
          <ProtoTable
            caption="Repairs"
            columns={[{ h: "Issue" }, { h: "Priority" }, { h: "Who pays" }, { h: "Status" }]}
            rows={(tickets?.items ?? []).map((k) => [
              k.issue,
              k.priority,
              k.cost_bearer,
              <StatusChip key="s" tone={TICKET_TONE[k.status as keyof typeof TICKET_TONE] ?? "info"}>{k.status}</StatusChip>,
            ])}
            empty="No repairs recorded."
          />
        </>
      )}
    </div>
  );
}

/** One tenant bill: lines, total, issue and void. */
export async function TenantBillView({ propertyId, tenancyId, billId }: { propertyId: string; tenancyId: string; billId: string }) {
  const [tenancy, bills] = await Promise.all([
    serverGet<TenancyRow>(`/tenancies/${tenancyId}`),
    serverGet<{ items: TenantBill[] }>(`/tenancies/${tenancyId}/bills`),
  ]);
  const back = `/properties/${propertyId}/tenancies/${tenancyId}?tab=bills`;
  const bill = bills?.items.find((b) => b.id === billId);
  if (!tenancy || !bill) {
    return (
      <div className="space-y-4">
        <BackLink href={back}>← Tenant bills</BackLink>
        <PageHeader title="Bill not found" />
        <p>This bill is not here. It may have been removed, or the link is old.</p>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <BackLink href={back}>← Tenant bills</BackLink>
      <PageHeader
        title={`${monthName(bill.period)} bill for ${tenancy.tenant.name}`}
        description={`${tenancy.unit_name ?? "Unit"} · ${billWords(bill.status)}${bill.number ? ` · ${bill.number}` : ""}`}
      />
      <ProtoTable
        caption="Bill lines. The total always equals the lines."
        columns={[{ h: "Kind" }, { h: "Description" }, { h: "Amount", num: true }]}
        rows={[
          ...bill.lines.map((l) => [l.kind.replace(/_/g, " "), l.description, money(l.amount)]),
          [<b key="t">Total</b>, "", <b key="v">{money(bill.total)}</b>],
        ]}
        empty="This bill has no lines."
      />
      <BillButtons billId={bill.id} status={bill.status} />
    </div>
  );
}
