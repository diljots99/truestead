import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { DebtsSubNav } from "@/components/accounts/DebtsSubNav";
import { BillStatusBadge } from "@/components/cards/BillStatusBadge";
import { UtilisationBar } from "@/components/cards/UtilisationBar";
import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BackLink, KeyValue, LinkButton, PageHeader, ProtoCard, ProtoTable, StatGrid, StatusChip } from "@/components/ui/Page";
import {
  type CardBill,
  type CardSummaryView,
  CHARGE_TYPE_WORDS,
  type CostReport,
  type EmiPlanView,
  factWord,
  FLAG_WORDS,
} from "@/lib/cards";
import { displayDate } from "@/lib/dates";
import type { ApiMoney } from "@/lib/format/money";

export interface Utilisation {
  overall: { used: ApiMoney; limit: ApiMoney; percent: string | null; excluded: string[]; note: string | null };
}

const link = "text-fg-link underline";

/** Cards and loans > Cards: what you owe on each card, how much of the limit is in use and when the bill is due. */
export function CardsScreen({ cards, util }: { cards: CardSummaryView[]; util: Utilisation | null }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Cards" actions={<LinkButton href="/accounts/new" primary>Add an account</LinkButton>} />
      <DebtsSubNav current="cards" />
      {util?.overall.note ? (
        <Alert tone="info" title="Some limits are Unknown">
          {util.overall.note} Left out: {util.overall.excluded.join(", ")}.
        </Alert>
      ) : null}
      <ProtoTable
        caption="Each card"
        columns={[
          { h: "Card" },
          { h: "Owed", num: true },
          { h: "Limit", num: true },
          { h: "Use of limit" },
          { h: "Bill due" },
          { h: "Action" },
        ]}
        empty="You haven't added a credit card yet. Add one under Accounts to see its bills here."
        rows={cards.map((c) => {
          const bill = c.latest_bill;
          return [
            <span key="n">
              <Link href={`/cards/${c.account_id}`} className={link}>
                {c.nickname}
              </Link>
              {c.last4 ? <>{" "}<MaskedNumber accountId={c.account_id} last4={c.last4} compact /></> : null}
            </span>,
            <Money key="o" value={c.owed.total} />,
            <Money key="l" value={c.limit} reason="limit not recorded" />,
            c.utilisation.percent === null ? (
              "Unknown"
            ) : (
              <span key="u">
                {c.utilisation.percent}%{c.utilisation.state === "over" ? <StatusChip tone="warning">Over your mark</StatusChip> : null}
              </span>
            ),
            bill?.due_date ? displayDate(bill.due_date) : bill ? "Unknown" : "No bill yet",
            <Link key="a" href={bill ? `/cards/${c.account_id}/bills/${bill.statement_id}` : `/cards/${c.account_id}`} className={link}>
              {bill ? "Open bill" : "Open card"}
              <span className="sr-only"> for {c.nickname}</span>
            </Link>,
          ];
        })}
      />
      <p className="text-sm">
        <Link href="/dues" className={link}>
          What is due
        </Link>
      </p>
    </div>
  );
}

/** Cards and loans > Card costs: fees, interest and benefits by kind, for each card. */
export function CardCostsScreen({ cards, netCost, year }: { cards: CostReport[]; netCost: ApiMoney; year: string }) {
  const label = `${year}-${String(Number(year) + 1).slice(2)}`;
  return (
    <div className="space-y-4">
      <PageHeader title="Card costs" />
      <DebtsSubNav current="costs" />
      <p className="text-sm text-fg-secondary">
        Net cost of all cards for {label}: <Money value={netCost} />
      </p>
      {cards.length === 0 ? <p className="text-fg-secondary">You have no cards, so there is nothing to add up.</p> : null}
      {cards.map((card) => (
        <section key={card.nickname} aria-label={card.nickname} className="space-y-2">
          <h2 className="text-base font-semibold">{card.nickname}</h2>
          {card.needs_type.length > 0 ? (
            <Alert tone="info" title={`${card.needs_type.length} charge(s) need a type`}>
              We guessed these from their wording. Check them so the totals stay right.
            </Alert>
          ) : null}
          <ProtoTable
            caption="What this card cost you and gave back"
            columns={[{ h: "Kind" }, { h: "Cost or benefit" }, { h: "Amount", num: true }, { h: "Lines", num: true }]}
            empty="No fees, interest or rewards in this period."
            rows={card.types.map((t) => [
              CHARGE_TYPE_WORDS[t.charge_type] ?? t.charge_type,
              t.kind === "benefit" ? "Benefit" : "Cost",
              <Money key="m" value={t.total} />,
              t.entry_ids.length,
            ])}
          />
          <p className="text-sm">
            Net cost of the card: <Money value={card.net_cost} />
          </p>
        </section>
      ))}
    </div>
  );
}

export interface CardBillLine {
  entryId: string;
  date: string | null;
  description: string;
  amount: ApiMoney;
}

/** A card bill: its figures, what was bought in the period and the payments counted against it. */
export function CardBillScreen({
  bill,
  cardId,
  points,
  lines,
}: {
  bill: CardBill;
  cardId: string;
  /** Closing reward points on this statement; null when the statement does not give them. */
  points: number | null;
  /** Purchases in the statement's period; null when the period is not recorded. */
  lines: CardBillLine[] | null;
}) {
  return (
    <div className="space-y-4">
      <BackLink href={`/cards/${cardId}`}>← {bill.card.nickname}</BackLink>
      <PageHeader title={`${bill.card.nickname} bill`} />
      <p className="flex flex-wrap items-center gap-2">
        <BillStatusBadge status={bill.status} onTime={bill.on_time} />
        <FactStatusBadge status={factWord(bill.fact_status)} />
        <span>{bill.due_date ? `Due ${displayDate(bill.due_date)}` : "Due date Unknown"}</span>
      </p>
      <StatGrid
        items={[
          { title: "Statement total", value: <Money value={bill.total_due} /> },
          { title: "Minimum due", value: <Money value={bill.minimum_due} /> },
          {
            title: "Paid",
            value: <Money value={bill.applied} />,
            note: bill.remaining ? (
              <>
                Left to pay <Money value={bill.remaining} />
              </>
            ) : undefined,
          },
          { title: "Reward points", value: points === null ? "Unknown" : points.toLocaleString("en-IN") },
        ]}
      />
      {bill.flags.map((flag) => (
        <Alert key={flag} tone="warning" title="Needs a look">
          {FLAG_WORDS[flag] ?? flag} {bill.unconfirmed ? <Money value={bill.unconfirmed} /> : null}
        </Alert>
      ))}
      {bill.interest_warning ? (
        <Alert tone="warning" title="Interest will be charged on what is unpaid">
          {bill.estimate ? (
            <p>
              Estimate: <Money value={bill.estimate.total} /> ({bill.estimate.monthly_rate}% a month plus GST).{" "}
              {bill.estimate.method}.
            </p>
          ) : (
            <p>Add the card&apos;s monthly rate under Card settings to see an estimate.</p>
          )}
        </Alert>
      ) : null}
      {bill.actual_vs_estimate ? (
        <p className="text-sm">
          The next statement charged <Money value={bill.actual_vs_estimate.actual} />; the estimate was{" "}
          <Money value={bill.actual_vs_estimate.estimate} />.
        </p>
      ) : null}
      {lines === null ? (
        <p className="text-fg-secondary">This bill has no statement period recorded, so its purchases are not listed.</p>
      ) : (
        <ProtoTable
          caption="Purchases recorded on the card in this statement's period"
          columns={[{ h: "Date" }, { h: "Description" }, { h: "Amount", num: true }]}
          empty="No purchases are recorded in this period."
          rows={lines.map((l) => [
            l.date ? displayDate(l.date) : "No date",
            <Link key="d" href={`/entries/${l.entryId}`} className={link}>
              {l.description}
            </Link>,
            <Money key="a" value={l.amount} />,
          ])}
        />
      )}
      <ProtoTable
        caption="Payments counted against this bill"
        columns={[{ h: "Date" }, { h: "Amount", num: true }]}
        empty="No matched payments yet."
        rows={bill.payments.map((p) => [displayDate(p.date), <Money key="a" value={p.amount} />])}
      />
    </div>
  );
}

/** Card EMIs: what is left on each plan, as the issuer describes it. */
export function EmiScreen({ cardId, plans, add }: { cardId: string; plans: EmiPlanView[]; add: React.ReactNode }) {
  return (
    <div className="space-y-4">
      <BackLink href={`/cards/${cardId}`}>← The card</BackLink>
      <PageHeader title="Card EMIs" />
      <ProtoTable
        caption="EMI plans on the card"
        columns={[{ h: "What" }, { h: "Months left" }, { h: "Monthly", num: true }, { h: "Still to pay", num: true }]}
        empty="This card has no EMI plans."
        rows={plans.map((p) => [
          <span key="w">
            EMI on <Money value={p.principal} />
            {p.state === "pre_closed" ? " (being pre-closed)" : p.state === "completed" ? " (finished)" : ""}
          </span>,
          p.instalments_remaining === null ? "Unknown" : `${p.instalments_remaining} of ${p.instalments_billed + p.instalments_remaining}`,
          <Money key="m" value={p.instalment_amount} />,
          <span key="s">
            <Money value={p.remaining_principal} /> <FactStatusBadge status={factWord(p.remaining_principal_status)} />
          </span>,
        ])}
      />
      {plans.map((p) =>
        p.principal_mismatch ? (
          <Alert key={p.id} tone="warning" title="The issuer's figure differs from the plan">
            <p>
              The statement says <Money value={p.principal_mismatch.issuer} /> is left. The plan works out{" "}
              <Money value={p.principal_mismatch.computed} />. We show the issuer&apos;s figure and have not changed the plan.
            </p>
          </Alert>
        ) : null,
      )}
      <p className="text-sm text-fg-secondary">The name of what was bought is not stored yet, so each plan is named by its amount.</p>
      {add}
    </div>
  );
}

export interface AddOns {
  add_ons: { id: string; last4: string; holder_name: string; active: boolean }[];
  spends_by_holder: { name: string; spent: ApiMoney }[];
}

/** Card settings: spending by holder this cycle, then the billing cycle form. */
export function CardSettingsScreen({ cardId, addOns, form }: { cardId: string; addOns: AddOns; form: React.ReactNode }) {
  const numberFor = (name: string) => addOns.add_ons.find((a) => a.holder_name === name)?.last4;
  const closed = addOns.add_ons.filter((a) => !a.active);
  return (
    <div className="space-y-4">
      <BackLink href={`/cards/${cardId}`}>← The card</BackLink>
      <PageHeader title="Card settings" />
      <ProtoTable
        caption="Spending by holder"
        columns={[{ h: "Add-on card holder" }, { h: "Spent this cycle", num: true }]}
        empty="No spending by holder yet."
        rows={addOns.spends_by_holder.map((s) => [
          `${s.name}${numberFor(s.name) ? ` ··${numberFor(s.name)}` : ""}`,
          <Money key="m" value={s.spent} />,
        ])}
      />
      {closed.length > 0 ? (
        <p className="text-sm text-fg-secondary">Closed add-on cards: {closed.map((a) => `··${a.last4} (${a.holder_name})`).join(", ")}.</p>
      ) : null}
      {form}
    </div>
  );
}

/** The card's bills, newest first, each opening its own page. */
export function CardBills({ cardId, bills }: { cardId: string; bills: CardBill[] }) {
  return (
    <ProtoTable
      caption="Bills"
      columns={[{ h: "Due" }, { h: "Total", num: true }, { h: "Status" }, { h: "Action" }]}
      empty="No bills yet. Add a statement or enter a bill."
      rows={bills.map((b) => [
        b.due_date ? displayDate(b.due_date) : "Due date Unknown",
        <Money key="t" value={b.total_due} />,
        <BillStatusBadge key="s" status={b.status} onTime={b.on_time} />,
        <Link key="a" href={`/cards/${cardId}/bills/${b.statement_id}`} className={link}>
          Open bill<span className="sr-only"> due {b.due_date ? displayDate(b.due_date) : "on an unknown date"}</span>
        </Link>,
      ])}
    />
  );
}

/** What is owed in its parts, how much of the limit is in use, and how that moved at each statement. */
export function CardFigures({
  card,
  threshold,
  trend,
}: {
  card: CardSummaryView;
  threshold: string;
  trend: { date: string; percent: string | null }[];
}) {
  return (
    <div className="space-y-4">
      <ProtoCard title="What you owe">
        <KeyValue
          rows={[
            ["Billed and not yet paid", <Money key="b" value={card.owed.billed} />],
            ["Spent since the last bill", <Money key="u" value={card.owed.unbilled} />],
            [
              `EMI principal not yet billed${card.owed.emi_derived ? " (worked out from the plan)" : ""}`,
              <Money key="e" value={card.owed.emi_unbilled} />,
            ],
            ["Total", <Money key="t" value={card.owed.total} />],
            ["Limit", <Money key="l" value={card.limit} reason="limit not recorded" />],
          ]}
        />
        <UtilisationBar percent={card.utilisation.percent} state={card.utilisation.state} threshold={threshold} label={card.nickname} />
      </ProtoCard>
      {trend.length > 0 ? (
        <ProtoTable
          caption="Use of the limit at each statement"
          columns={[{ h: "Statement date" }, { h: "In use", num: true }]}
          rows={trend.map((p) => [displayDate(p.date), p.percent === null ? "Unknown" : `${p.percent}%`])}
        />
      ) : null}
    </div>
  );
}
