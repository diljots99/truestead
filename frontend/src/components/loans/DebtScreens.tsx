import Link from "next/link";
import type { ReactNode } from "react";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { DebtsSubNav } from "@/components/accounts/DebtsSubNav";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { LinkButton, PageHeader, ProtoCard, ProtoTable } from "@/components/ui/Page";
import type { CardSummaryView } from "@/lib/cards";
import { displayDate } from "@/lib/dates";
import { formatMoney } from "@/lib/format/money";
import { type LoanTotals, type LoanView, type ScheduleViewData, statusWords, type TermView } from "@/lib/loans";

/** The terms in force: the latest one not replaced by another. */
export function currentTerm(terms: TermView[]): TermView | null {
  const live = terms.filter((t) => !t.superseded).sort((a, b) => a.effective_from.localeCompare(b.effective_from));
  return live[live.length - 1] ?? null;
}

/** "8.5% · EMI ₹32,500.00 on day 5", with only the parts that are recorded. */
export function termLine(loan: LoanView, term: TermView | null): string {
  const parts: string[] = [];
  if (term?.effective_rate) parts.push(`${term.effective_rate}%`);
  if (term?.emi_amount) {
    const day = loan.emi_day ?? (loan.next_due ? Number(loan.next_due.slice(8)) : null);
    parts.push(`EMI ${formatMoney(term.emi_amount).text}${day ? ` on day ${day}` : ""}`);
  }
  return parts.join(" · ") || statusWords(loan.outstanding_status);
}

const STRETCHED = "after:absolute after:inset-0";
const TILE = "relative block space-y-1 rounded-card border bg-surface p-4 hover:bg-surface-sunken";

/** Cards and loans: a tile for each debt, then the chosen loan's prepayment sum and next six payments. */
export function DebtsScreen({
  loans,
  totals,
  cards,
  terms,
  selected,
  schedule,
  prepay,
}: {
  loans: LoanView[];
  totals: LoanTotals | null;
  cards: CardSummaryView[];
  terms: Record<string, TermView[]>;
  selected: LoanView | null;
  schedule: ScheduleViewData | null;
  prepay: ReactNode;
}) {
  const next = (schedule?.rows ?? []).filter((r) => r.kind === "projection").slice(0, 6);
  return (
    <div className="space-y-4">
      <PageHeader title="Loans and prepay" actions={<LinkButton href="/accounts/new" primary>Add an account</LinkButton>} />
      <DebtsSubNav current="loans" />
      {totals ? (
        <p className="text-sm text-fg-secondary">
          Loans: you owe <Money value={totals.total_outstanding} />. Your share is <Money value={totals.my_share} />.
          {totals.unknown_count > 0
            ? ` ${totals.unknown_count} with an unknown balance ${totals.unknown_count === 1 ? "is" : "are"} left out.`
            : ""}
        </p>
      ) : null}
      {loans.length === 0 && cards.length === 0 ? (
        <p className="max-w-reading text-fg-secondary">You haven&apos;t added a loan or a card yet.</p>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {loans.map((loan) => (
            <div key={loan.id} className={`${TILE} ${selected?.id === loan.id ? "border-action-primary" : "border-line-subtle"}`}>
              <span className="block text-base font-semibold">
                <Link href={`/loans/${loan.id}`} aria-current={selected?.id === loan.id ? "true" : undefined} className={STRETCHED}>
                  {loan.nickname}
                </Link>
                {loan.last4 ? <>{" "}<MaskedNumber accountId={loan.financial_account_id} last4={loan.last4} compact /></> : null}
              </span>
              <span className="block font-serif text-3xl font-semibold">
                <Money value={loan.outstanding} reason="not enough is recorded" />
              </span>
              <span className="block text-sm text-fg-secondary">
                {termLine(loan, currentTerm(terms[loan.id] ?? []))}
                {selected?.id === loan.id ? " · shown below" : ""}
              </span>
              {loan.held_in_someone_elses_name ? (
                <span className="block text-xs text-fg-secondary">Held in someone else&apos;s name</span>
              ) : null}
            </div>
          ))}
          {cards.map((card) => (
            <div key={card.account_id} className={`${TILE} border-line-subtle`}>
              <span className="block text-base font-semibold">
                <Link href={`/cards/${card.account_id}`} className={STRETCHED}>
                  {card.nickname}
                </Link>
                {card.last4 ? <>{" "}<MaskedNumber accountId={card.account_id} last4={card.last4} compact /></> : null}
              </span>
              <span className="block font-serif text-3xl font-semibold">
                <Money value={card.owed.total} />
              </span>
              <span className="block text-sm text-fg-secondary">
                {card.latest_bill?.due_date ? `Due ${displayDate(card.latest_bill.due_date)}` : "No due date yet"} · limit{" "}
                {card.limit ? formatMoney(card.limit).text : "Unknown"}
              </span>
            </div>
          ))}
        </div>
      )}
      {selected ? (
        <>
          <ProtoCard title={`What if you prepay the ${selected.nickname.toLowerCase()}?`}>
            {prepay}
            <p className="text-sm text-fg-secondary">
              Projection, not advice. Assumes the rate and EMI do not change. Truestead does not move money.
            </p>
          </ProtoCard>
          {next.length === 0 ? (
            <Alert tone="info" title="No projection yet">
              {schedule?.reason ?? "There isn't enough recorded to work out the next payments."}
            </Alert>
          ) : (
            <ProtoTable
              caption="Next six payments, projection"
              columns={[
                { h: "Date" },
                { h: "Payment", num: true },
                { h: "Interest", num: true },
                { h: "Principal", num: true },
                { h: "Left to pay", num: true },
              ]}
              rows={next.map((r) => [
                displayDate(r.due_date),
                <Money key="e" value={r.emi} />,
                <Money key="i" value={r.interest} />,
                <Money key="p" value={r.principal} />,
                <Money key="c" value={r.closing} />,
              ])}
            />
          )}
        </>
      ) : null}
    </div>
  );
}
