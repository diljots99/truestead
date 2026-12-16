import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import { AdvanceDialog } from "@/components/obligations/AdvanceDialog";
import { MandateForm } from "@/components/obligations/MandateForm";
import { ProposalInbox } from "@/components/obligations/MatchPanel";
import { OccurrenceActions } from "@/components/obligations/OccurrenceActions";
import { RemoveBill } from "@/components/obligations/RemoveBill";
import { RecordAmountForm } from "@/components/obligations/RecordAmountForm";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { KeyValue, LinkButton, NotAvailableYet, PageHeader, ProtoCard, ProtoTable, StatGrid, StatusChip } from "@/components/ui/Page";
import { displayDate } from "@/lib/dates";
import type { OccurrenceDetailView } from "@/lib/obligations";

const CLOSED = ["skipped", "waived", "cancelled"];

const HOW: Record<string, string> = {
  auto: "Matched automatically",
  manual: "Matched by you",
  cash_link: "Linked as a cash payment",
};

/** One bill: what is due, the payments against it, what is suggested and what is set to remind. */
export function OccurrenceDetail({
  occurrence: o,
  accounts = [],
  newDesign = false,
}: {
  occurrence: OccurrenceDetailView;
  accounts?: { id: string; name: string }[];
  newDesign?: boolean;
}) {
  const live = o.matches.find((m) => m.state !== "voided");
  if (newDesign) {
    const paid = o.matches.filter((m) => m.state !== "voided").reduce((t, m) => t.plus(m.amount.amount), new Decimal(0));
    const total = o.amount ? new Decimal(o.amount.amount) : null;
    const left = total ? Decimal.max(total.minus(paid), 0) : null;
    return (
      <div className="space-y-4">
        <p>
          <Link href="/upcoming" className="text-sm text-fg-link underline">
            ← Bills
          </Link>
        </p>
        <PageHeader
          title={o.payee_label}
          description={`Due ${displayDate(o.due_date)}`}
          actions={
            left?.gt(0) && !CLOSED.includes(o.status) ? (
              <LinkButton href={`/payments/new?bill=${o.id}`} primary>
                Record a payment
              </LinkButton>
            ) : null
          }
        />
        <StatGrid
          items={[
            { title: "Bill amount", value: <Money value={o.amount} reason="no amount yet" />, note: `Due ${displayDate(o.due_date)}` },
            { title: "Paid so far", value: <Money value={{ amount: paid.toFixed(2), currency: "INR" }} /> },
            { title: "Left to pay", value: left ? <Money value={{ amount: left.toFixed(2), currency: "INR" }} /> : "Unknown", note: <StatusBadge status={o.status} daysOverdue={o.days_overdue} /> },
          ]}
        />
        <div className="grid gap-3 lg:grid-cols-2">
          <ProtoCard title="Details">
            <KeyValue
              rows={[
                ["Status", <StatusBadge key="s" status={o.status} daysOverdue={o.days_overdue} />],
                ["Biller", o.payee_label],
                ["Due date", displayDate(o.due_date)],
                ["How it is paid", o.paying_account_label ? `Autopay from ${o.paying_account_label}` : "You pay it"],
                ["Where it came from", o.bill ? "Read from a bill you added" : "Entered by you or repeating"],
              ]}
            />
          </ProtoCard>
          <ProtoCard title="Payments for this bill">
            <ProtoTable
              caption="Payments applied"
              columns={[{ h: "Payment" }, { h: "Applied to this bill", num: true }, { h: "State" }]}
              rows={o.matches.map((m) => [
                m.line_id ? (
                  <Link key="p" href={`/payments/${m.line_id}`} className="text-fg-link underline">
                    {HOW[m.how] ?? "Matched"}
                  </Link>
                ) : (
                  (HOW[m.how] ?? "Matched")
                ),
                <Money key="a" value={m.amount} />, <StatusChip key="s" tone={m.state === "voided" ? "neutral" : "success"}>{m.state === "voided" ? "Reversed" : "Active"}</StatusChip>])}
              empty="No payment matched yet."
            />
          </ProtoCard>
          <ProtoCard title="What the amount is made of">
            <NotAvailableYet>Bill breakdowns (the parts of a bill) are not stored yet.</NotAvailableYet>
          </ProtoCard>
          <ProtoCard title="Who bears this bill">
            <NotAvailableYet>Splitting a bill between people is not stored yet, so the household pays all of it.</NotAvailableYet>
          </ProtoCard>
          <ProtoCard title="Reminders and autopay">
            <KeyValue
              rows={[
                ["Remind me", o.reminders.length === 0 ? "None set" : o.reminders.map((r) => displayDate(r.due_at.slice(0, 10))).join(", ")],
                ["Autopay", o.paying_account_label ? `On, from ${o.paying_account_label}` : "Not set up"],
              ]}
            />
          </ProtoCard>
        </div>
        {o.coverage ? (
          <p>
            Paid in advance for {o.coverage.periods_covered} periods, <Money value={o.coverage.effective_per_period} /> each.
          </p>
        ) : null}
        <ProposalInbox proposals={o.proposals} />
        {o.bill || o.amount ? null : <RecordAmountForm occurrenceId={o.id} />}
        {live && !o.coverage ? (
          <AdvanceDialog obligationId={o.obligation_id} matchId={live.id} firstOccurrenceId={o.id} paidAmount={live.amount.amount} />
        ) : null}
        <OccurrenceActions occurrenceId={o.id} status={o.status} />
        {accounts.length > 0 ? <MandateForm obligationId={o.obligation_id} accounts={accounts} /> : null}
        <RemoveBill occurrenceId={o.id} closed={CLOSED.includes(o.status)} paid={paid.gt(0)} />
      </div>
    );
  }
  return (
    <div className="max-w-reading space-y-6">
      <header className="space-y-1">
        <h1 className="font-serif text-3xl font-semibold">{o.payee_label}</h1>
        <p className="text-fg-secondary">
          Due {displayDate(o.due_date)} · <Money value={o.amount} /> ·{" "}
          <StatusBadge status={o.status} daysOverdue={o.days_overdue} />
        </p>
        {o.bill ? (
          <p className="text-sm text-fg-secondary">
            Bill received ({o.bill.status === "needs_review" ? "needs a look" : "read"}).
          </p>
        ) : null}
      </header>
      {o.coverage ? (
        <p>
          Paid in advance for {o.coverage.periods_covered} periods,{" "}
          <Money value={o.coverage.effective_per_period} /> each.
        </p>
      ) : null}
      <section aria-labelledby="matches" className="space-y-2">
        <h2 id="matches" className="text-xl font-semibold">
          Payments
        </h2>
        {o.matches.length === 0 ? <p className="text-fg-secondary">No payment matched yet.</p> : null}
        <ul>
          {o.matches.map((m) => (
            <li key={m.id}>
              <Money value={m.amount} /> · {HOW[m.how] ?? "Matched"}
              {m.state === "voided" ? " (undone)" : ""}
            </li>
          ))}
        </ul>
      </section>
      <ProposalInbox proposals={o.proposals} />
      {o.bill || o.amount ? null : <RecordAmountForm occurrenceId={o.id} />}
      {live && !o.coverage ? (
        <AdvanceDialog
          obligationId={o.obligation_id}
          matchId={live.id}
          firstOccurrenceId={o.id}
          paidAmount={live.amount.amount}
        />
      ) : null}
      <section aria-labelledby="reminders" className="space-y-2">
        <h2 id="reminders" className="text-xl font-semibold">
          Reminders
        </h2>
        {o.reminders.length === 0 ? <p className="text-fg-secondary">None set.</p> : null}
        <ul>
          {o.reminders.map((r) => (
            <li key={r.due_at}>{displayDate(r.due_at.slice(0, 10))}</li>
          ))}
        </ul>
      </section>
      <OccurrenceActions occurrenceId={o.id} status={o.status} />
      {accounts.length > 0 ? <MandateForm obligationId={o.obligation_id} accounts={accounts} /> : null}
    </div>
  );
}
