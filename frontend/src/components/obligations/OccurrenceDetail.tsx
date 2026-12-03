import { Money } from "@/components/Money";
import { AdvanceDialog } from "@/components/obligations/AdvanceDialog";
import { MandateForm } from "@/components/obligations/MandateForm";
import { ProposalInbox } from "@/components/obligations/MatchPanel";
import { OccurrenceActions } from "@/components/obligations/OccurrenceActions";
import { RecordAmountForm } from "@/components/obligations/RecordAmountForm";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { displayDate } from "@/lib/dates";
import type { OccurrenceDetailView } from "@/lib/obligations";

const HOW: Record<string, string> = {
  auto: "Matched automatically",
  manual: "Matched by you",
  cash_link: "Linked as a cash payment",
};

/** One bill: what is due, the payments against it, what is suggested and what is set to remind. */
export function OccurrenceDetail({
  occurrence: o,
  accounts = [],
}: {
  occurrence: OccurrenceDetailView;
  accounts?: { id: string; name: string }[];
}) {
  const live = o.matches.find((m) => m.state !== "voided");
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
