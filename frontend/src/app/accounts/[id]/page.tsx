import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { OpeningBalanceForm } from "@/components/ledger/OpeningBalanceForm";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { displayDate, householdToday } from "@/lib/dates";

export const metadata: Metadata = { title: "Account" };

const NATURE_WORDS = { owned: "You have", owed: "You owe" } as const;

async function AccountView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const api = await serverApi();
  const today = householdToday();
  const [account, balance] = await Promise.all([
    api.GET("/ledger-accounts/{accountId}", { params: { path: { accountId: id } } }),
    api.GET("/ledger-accounts/{accountId}/balance", {
      params: { path: { accountId: id }, query: { as_of: today } },
    }),
  ]);
  if (!account.data || !balance.data) {
    return (
      <Alert tone="warning" title="Account not found">
        It may belong to someone else in the household.
      </Alert>
    );
  }
  const entries = balance.data.entries?.results ?? [];
  const money = account.data.type === "asset" || account.data.type === "liability";
  const hasOpening = entries.some((e) => e.kind === "opening_balance");
  const nature = balance.data.nature ?? "owned";
  return (
    <div className="max-w-reading space-y-6">
      <header className="space-y-1">
        <h1 className="font-serif text-3xl font-semibold">{account.data.name}</h1>
        <p className="text-sm text-fg-muted">As of {displayDate(today)}</p>
      </header>
      <section aria-labelledby="balance-heading" className="space-y-1">
        <h2 id="balance-heading" className="text-lg font-semibold">
          {NATURE_WORDS[nature]}
        </h2>
        <p className="text-3xl">
          <Money value={balance.data.balance} />
        </p>
      </section>
      {money && !hasOpening && entries.length === 0 ? (
        <section aria-labelledby="opening-heading" className="space-y-3">
          <h2 id="opening-heading" className="text-lg font-semibold">
            Where did this account start?
          </h2>
          <p className="text-fg-secondary">
            If it already had money in it (or a bill owing) when you began tracking, enter that here so
            every later balance is right.
          </p>
          <OpeningBalanceForm accountId={id} accountType={account.data.type} today={today} />
        </section>
      ) : null}
      <section aria-labelledby="entries-heading" className="space-y-2">
        <h2 id="entries-heading" className="text-lg font-semibold">
          Recent entries
        </h2>
        {entries.length === 0 ? (
          <p className="text-fg-secondary">Nothing recorded in this account yet.</p>
        ) : (
          <ul className="divide-y divide-line-subtle">
            {entries.map((e) => (
              <li key={e.id} className="py-2">
                <Link href={`/entries/${e.id}`} className="underline">
                  {e.description || "Entry"}
                </Link>
                <span className="ml-2 text-sm text-fg-muted">{e.date ? displayDate(e.date) : ""}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

export default function AccountPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the account" rows={4} />}>
      <AccountView params={params} />
    </Suspense>
  );
}
