import type { Metadata } from "next";
import { Suspense, type ReactNode } from "react";

import { CycleForm } from "@/components/cards/CardForms";
import { CardSettingsScreen } from "@/components/cards/CardScreens";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { cardsGet } from "@/lib/cardsApi";
import { displayDate } from "@/lib/dates";
import { Money } from "@/components/Money";
import type { ApiMoney } from "@/lib/format/money";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Billing cycle and add-on cards" };

interface Cycle {
  current: { statement_day: number; due_days: number; monthly_rate: string | null; status: string } | null;
  proposal: { statement_day: number; due_days: number } | null;
  next: { statement_date: string; due_date: string; label: string } | null;
}

interface AddOns {
  add_ons: { id: string; last4: string; holder_name: string; active: boolean }[];
  spends_by_holder: { name: string; spent: ApiMoney }[];
}

async function SettingsView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [cycle, addOns] = await Promise.all([
    cardsGet<Cycle>(`/cards/${id}/cycle`),
    cardsGet<AddOns>(`/cards/${id}/add-ons`),
  ]);
  if (!cycle || !addOns) {
    return (
      <Alert tone="warning" title="Couldn't load this card's settings">
        It may belong to someone else in the household.
      </Alert>
    );
  }
  if (await newDesignOn()) {
    const known = cycle.current ?? cycle.proposal;
    return (
      <CardSettingsScreen
        cardId={id}
        addOns={addOns}
        form={
          <CycleForm
            accountId={id}
            today={await requestToday()}
            initial={
              known
                ? { statementDay: known.statement_day, dueDays: known.due_days, monthlyRate: cycle.current?.monthly_rate ?? null }
                : null
            }
          />
        }
      />
    );
  }
  return (
    <div className="space-y-8">
      <section aria-labelledby="cycle" className="space-y-2">
        <h2 id="cycle" className="text-lg font-semibold">
          Billing cycle
        </h2>
        {cycle.current ? (
          <p>
            Statement on day {cycle.current.statement_day} of the month, due {cycle.current.due_days} days
            later
            {cycle.current.monthly_rate
              ? `, interest ${cycle.current.monthly_rate}% a month`
              : ", interest rate Unknown"}
            .
          </p>
        ) : cycle.proposal ? (
          <Alert tone="info" title="Suggested from your past statements">
            Statement on day {cycle.proposal.statement_day}, due {cycle.proposal.due_days} days later. This is
            a suggestion until you confirm it.
          </Alert>
        ) : (
          <p className="text-fg-secondary">Unknown. Add two statements and we will suggest a cycle.</p>
        )}
        {cycle.next ? (
          <p className="text-sm text-fg-secondary">
            Next statement {displayDate(cycle.next.statement_date)}, due {displayDate(cycle.next.due_date)} (
            {cycle.next.label}).
          </p>
        ) : null}
      </section>
      <section aria-labelledby="addons" className="space-y-2">
        <h2 id="addons" className="text-lg font-semibold">
          Add-on cards
        </h2>
        {addOns.add_ons.length === 0 ? (
          <p className="text-fg-secondary">No add-on cards.</p>
        ) : (
          <ul className="space-y-1">
            {addOns.add_ons.map((a) => (
              <li key={a.id}>
                Ending {a.last4}, {a.holder_name}
                {a.active ? "" : " (closed)"}
              </li>
            ))}
          </ul>
        )}
        <h3 className="font-medium">Spending by holder</h3>
        <ul className="space-y-1 text-sm">
          {addOns.spends_by_holder.map((s) => (
            <li key={s.name}>
              {s.name}: <Money value={s.spent} />
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function OldFrame({ children }: { children: ReactNode }) {
  return (
    <div className="max-w-reading space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Billing cycle and add-on cards</h1>
      {children}
    </div>
  );
}

async function Body({ params }: { params: Promise<{ id: string }> }) {
  if (await newDesignOn()) return <SettingsView params={params} />;
  return (
    <OldFrame>
      <SettingsView params={params} />
    </OldFrame>
  );
}

export default function SettingsPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <OldFrame>
          <Skeleton label="Loading the settings" rows={4} />
        </OldFrame>
      }
    >
      <Body params={params} />
    </Suspense>
  );
}
