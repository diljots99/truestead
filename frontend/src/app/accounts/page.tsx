import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AccountCard } from "@/components/accounts/AccountCard";
import { AccountTileCard } from "@/components/accounts/AccountScreens";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/Skeleton";
import { TYPE_LABEL, TYPE_ORDER } from "@/lib/accounts";
import { serverApi } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";
import { StatTile } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Accounts" };

async function AccountsView({ searchParams }: { searchParams: Promise<{ basis?: string }> }) {
  const { basis: raw } = await searchParams;
  const basis = raw === "legal" ? "legal" : "responsibility";
  const api = await serverApi();
  const { data } = await api.GET("/financial-accounts", { params: { query: { basis } } });
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your accounts">
        Try again in a moment.
      </Alert>
    );
  }
  const rows = data.results ?? [];
  if (rows.length === 0) {
    return (
      <div className="max-w-reading space-y-3">
        <p className="text-fg-secondary">You haven&apos;t added any accounts yet. Add the first one to see your balances here.</p>
        <Link href="/accounts/new" className={`${BUTTON_PRIMARY} inline-flex items-center`}>
          Add your first account
        </Link>
      </div>
    );
  }
  const totals = data.totals;
  if (await newDesignOn()) {
    const bank = rows.filter((a) => a.type !== "credit_card");
    const today = await requestToday();
    return (
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <StatTile title="Money you have" value={<Money value={totals?.my_assets ?? null} />} note={basis === "legal" ? "Counted by name" : "Counted by who pays"} />
          <StatTile title="Money you owe" value={<Money value={totals?.my_liabilities ?? null} />} note="Cards and loans are under Cards and Loans" />
        </div>
        {totals?.incomplete ? (
          <Alert tone="warning" title="These totals are incomplete">
            {totals.excluded_account_ids?.length ?? 0} account(s) are left out because their balance is Unknown.
          </Alert>
        ) : null}
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {bank.map((a) => (
            <AccountTileCard key={a.id} account={a} today={today} />
          ))}
        </div>
        <p className="text-sm text-fg-secondary">
          Counting by{" "}
          <Link className="text-fg-link underline" href={basis === "legal" ? "/accounts" : "/accounts?basis=legal"}>
            {basis === "legal" ? "who pays" : "name on the account"}
          </Link>
          .
        </p>
      </div>
    );
  }
  return (
    <div className="space-y-8">
      <section aria-label="Totals" className="flex flex-wrap items-start gap-8">
        <div>
          <p className="text-sm text-fg-secondary">Money you have</p>
          <p className="text-2xl">
            <Money value={totals?.my_assets ?? null} />
          </p>
        </div>
        <div>
          <p className="text-sm text-fg-secondary">Money you owe</p>
          <p className="text-2xl">
            <Money value={totals?.my_liabilities ?? null} />
          </p>
        </div>
        <nav aria-label="Whose share" className="ml-auto flex gap-2 text-sm">
          <Link href="/accounts" aria-current={basis === "responsibility" ? "page" : undefined} className={basis === "responsibility" ? "font-semibold underline" : "underline"}>
            Who pays
          </Link>
          <Link href="/accounts?basis=legal" aria-current={basis === "legal" ? "page" : undefined} className={basis === "legal" ? "font-semibold underline" : "underline"}>
            By name
          </Link>
        </nav>
      </section>
      {totals?.incomplete ? (
        <Alert tone="warning" title="These totals are incomplete">
          {totals.excluded_account_ids?.length ?? 0} account(s) are left out because their balance is Unknown.
        </Alert>
      ) : null}
      {TYPE_ORDER.map((type) => {
        const group = rows.filter((a) => a.type === type);
        if (group.length === 0) return null;
        return (
          <section key={type} aria-labelledby={`group-${type}`} className="space-y-3">
            <h2 id={`group-${type}`} className="text-lg font-semibold">
              {TYPE_LABEL[type]}s
            </h2>
            <div className="grid gap-3 md:grid-cols-2">
              {group.map((account) => (
                <AccountCard key={account.id} account={account} basis={basis} />
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}

export default function AccountsPage({ searchParams }: { searchParams: Promise<{ basis?: string }> }) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="font-serif text-3xl font-semibold">Accounts</h1>
        <Link href="/accounts/new" className={`${BUTTON_PRIMARY} ml-auto inline-flex items-center`}>
          Add an account
        </Link>
      </div>
      <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
        <AccountsView searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
