import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { Suspense, type ReactNode } from "react";

import { AccountUpiIds } from "@/components/accounts/AccountUpiIds";
import { AccountTransactions } from "@/components/accounts/AccountTransactions";
import { DepositDetail } from "@/components/accounts/DepositTerms";
import { CoverageMap } from "@/components/accounts/CoverageMap";
import { HoldingsEditor } from "@/components/accounts/HoldingsEditor";
import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { StatementForm } from "@/components/accounts/StatementForm";
import { OpeningBalanceForm } from "@/components/ledger/OpeningBalanceForm";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { moneyAccounts, natureWords, typeLabel } from "@/lib/accounts";
import { serverApi } from "@/lib/bff";
import { displayDate } from "@/lib/dates";
import { requestToday } from "@/lib/today";

const STATE_WORDS: Record<string, string> = {
  open: "Not reconciled",
  reconciled: "Reconciled",
  broken: "Needs attention",
  superseded: "Replaced",
};

export const metadata: Metadata = { title: "Account" };

async function AccountView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const api = await serverApi();
  const today = await requestToday();
  const [account, versions, people, statements, coverage] = await Promise.all([
    api.GET("/financial-accounts/{accountId}", { params: { path: { accountId: id } } }),
    api.GET("/financial-accounts/{accountId}/holdings", { params: { path: { accountId: id } } }),
    api.GET("/people", { params: { query: { active: true } } }),
    api.GET("/statements", { params: { query: { account_id: id } } }),
    api.GET("/financial-accounts/{accountId}/coverage", { params: { path: { accountId: id } } }),
  ]);
  if (!account.data) {
    return (
      <Alert tone="warning" title="Account not found">
        It may belong to someone else in the household.
      </Alert>
    );
  }
  const a = account.data;
  const isDeposit = a.type === "fixed_deposit" || a.type === "recurring_deposit";
  const [deposit, all] = isDeposit
    ? await Promise.all([
        api.GET("/deposits/{accountId}", { params: { path: { accountId: id } } }),
        api.GET("/financial-accounts"),
      ])
    : [null, null];
  const history = versions.data ?? [];
  const current = a.current_holders;
  const peopleList = (people.data?.results ?? []).map((p) => ({ id: p.id, display_name: p.display_name }));
  const canEdit = Boolean(people.data); // the owner can list people; members can too, but writes are refused
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  if (newDesign) {
    // New design (specs/026 US4): the transactions come first; holders, statements and UPI ids are a tab away.
    const panels: Record<string, ReactNode> = {
      transactions: (
        <div className="space-y-6">
          <section aria-labelledby="entries-heading" className="space-y-2">
            <h2 id="entries-heading" className="text-lg font-semibold">
              Transactions
            </h2>
            <AccountTransactions
              accountId={a.id}
              ledgerAccountId={a.ledger_account_id}
              owing={a.type === "credit_card" || a.type === "loan"}
            />
          </section>
        </div>
      ),
      details: (
        <div className="space-y-8">
          {deposit?.data ? (
            <DepositDetail
              deposit={deposit.data}
              linkable={moneyAccounts(all?.data?.results ?? [])}
              today={today}
              canEdit={Boolean(people.data)}
            />
          ) : null}
          <section aria-labelledby="number-heading" className="space-y-2">
            <h2 id="number-heading" className="text-lg font-semibold">
              Account number
            </h2>
            <MaskedNumber accountId={a.id} last4={a.last4} hasFullNumber={Boolean(a.has_full_number)} canReveal />
          </section>
          {!a.opening_balance_known ? (
            <section aria-labelledby="opening-heading" className="space-y-3">
              <h2 id="opening-heading" className="text-lg font-semibold">
                Set the opening balance
              </h2>
              <OpeningBalanceForm accountId={a.id} accountType={a.type === "credit_card" ? "liability" : "asset"} today={today} financial />
            </section>
          ) : null}
          <section aria-labelledby="holders-heading" className="space-y-3">
            <h2 id="holders-heading" className="text-lg font-semibold">
              Who holds it
            </h2>
            <ul className="space-y-3">
              {history.map((v) => (
                <li key={v.id} className="rounded-card border border-line-subtle p-3">
                  <p className="text-sm text-fg-secondary">
                    From {displayDate(v.effective_from)}
                    {v.reason ? `: ${v.reason}` : ""}
                  </p>
                  <ul className="mt-1 text-sm">
                    {v.shares.map((s) => (
                      <li key={s.person_id}>
                        {s.display_name}: {s.legal_pct}% by name, {s.responsibility_pct}% pays
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
            <h3 className="text-base font-semibold">Change who holds it</h3>
            <HoldingsEditor
              accountId={a.id}
              people={peopleList}
              today={today}
              initial={(current?.shares ?? []).map((s) => ({
                personId: s.person_id,
                legal: s.legal_pct,
                responsibility: s.responsibility_pct,
                linked: s.legal_pct === s.responsibility_pct,
              }))}
            />
            {!canEdit ? <p className="text-sm text-fg-muted">Only the owner can change this.</p> : null}
          </section>
        </div>
      ),
      statements: (
        <div className="space-y-8">
          <section aria-labelledby="coverage-heading" className="space-y-3">
            <h2 id="coverage-heading" className="text-lg font-semibold">
              Statement coverage
            </h2>
            {a.statements_expected ? (
              <CoverageMap months={coverage.data?.months ?? []} label="Statement coverage by month" />
            ) : (
              <p className="text-fg-secondary">Statements aren&apos;t expected for this account, so none are marked missing.</p>
            )}
            <Link href="/coverage" className="text-sm underline">
              See every missing statement
            </Link>
          </section>
          <section aria-labelledby="statements-heading" className="space-y-3">
            <h2 id="statements-heading" className="text-lg font-semibold">
              Statements
            </h2>
            {(statements.data?.results ?? []).length === 0 ? (
              <p className="text-fg-secondary">No statements added yet.</p>
            ) : (
              <ul className="divide-y divide-line-subtle">
                {(statements.data?.results ?? []).map((st) => (
                  <li key={st.id} className="flex flex-wrap items-center gap-2 py-2">
                    <Link href={`/accounts/${a.id}/statements/${st.id}`} className="underline">
                      {displayDate(st.period_start)} to {displayDate(st.period_end)}
                    </Link>
                    <span className="text-sm text-fg-secondary">{STATE_WORDS[st.state] ?? st.state}</span>
                    <Money value={st.closing_balance} />
                  </li>
                ))}
              </ul>
            )}
            <h3 className="text-base font-semibold">Add a statement</h3>
            <StatementForm accountId={a.id} currency={a.currency} today={today} />
          </section>
        </div>
      ),
      upi: (
        <div>
          <AccountUpiIds accountId={a.id} canEdit={canEdit} />
        </div>
      ),
    };
    return (
      <div className="space-y-6">
        <p>
          <Link href="/accounts" className="text-sm text-fg-link underline">
            ← Accounts and debts
          </Link>
        </p>
        <PageHeader
          title={a.nickname}
          description={`${typeLabel(a.type)}${a.institution ? ` · ${a.institution.name}` : ""} · opened ${displayDate(a.open_date)}`}
          actions={
            <Link
              href="/record"
              className="inline-flex min-h-10 items-center rounded-control bg-action-primary px-4 text-sm font-medium text-fg-on-primary hover:bg-action-primary-hover"
            >
              Record
            </Link>
          }
        />
        <section aria-labelledby="balance-heading" className="space-y-1">
          <h2 id="balance-heading" className="text-lg font-semibold">
            {natureWords(a.nature)}
          </h2>
          <p className="text-3xl">
            <Money value={a.balance ?? null} />
          </p>
          {a.balance_status === "Unknown" ? (
            <p className="text-fg-secondary">The opening balance isn&apos;t known yet, so this shows as Unknown.</p>
          ) : (
            <p className="text-fg-secondary">
              Your share: <Money value={a.my_share ?? null} />
              {a.my_pct ? ` (${a.my_pct}%)` : ""}
            </p>
          )}
          {a.held_by_others ? <p className="text-sm text-fg-secondary">Held in someone else&apos;s name.</p> : null}
        </section>
        <Tabs
          label="Account"
          tabs={[
            { id: "transactions", label: "Transactions" },
            { id: "statements", label: "Statements" },
            { id: "details", label: "Details" },
            { id: "upi", label: "UPI ids" },
          ]}
          panels={panels}
        />
      </div>
    );
  }
  return (
    <div className="max-w-reading space-y-8">
      <header className="space-y-1">
        <h1 className="font-serif text-3xl font-semibold">{a.nickname}</h1>
        <p className="text-fg-secondary">
          {typeLabel(a.type)}
          {a.institution ? ` · ${a.institution.name}` : ""} · opened {displayDate(a.open_date)}
        </p>
      </header>
      <section aria-labelledby="balance-heading" className="space-y-1">
        <h2 id="balance-heading" className="text-lg font-semibold">
          {natureWords(a.nature)}
        </h2>
        <p className="text-3xl">
          <Money value={a.balance ?? null} />
        </p>
        {a.balance_status === "Unknown" ? (
          <p className="text-fg-secondary">The opening balance isn&apos;t known yet, so this shows as Unknown.</p>
        ) : (
          <p className="text-fg-secondary">
            Your share: <Money value={a.my_share ?? null} />
            {a.my_pct ? ` (${a.my_pct}%)` : ""}
          </p>
        )}
        {a.held_by_others ? <p className="text-sm text-fg-secondary">Held in someone else&apos;s name.</p> : null}
      </section>
      {deposit?.data ? (
        <DepositDetail
          deposit={deposit.data}
          linkable={moneyAccounts(all?.data?.results ?? [])}
          today={today}
          canEdit={Boolean(people.data)}
        />
      ) : null}
      <section aria-labelledby="number-heading" className="space-y-2">
        <h2 id="number-heading" className="text-lg font-semibold">
          Account number
        </h2>
        <MaskedNumber accountId={a.id} last4={a.last4} hasFullNumber={Boolean(a.has_full_number)} canReveal />
      </section>
      {!a.opening_balance_known ? (
        <section aria-labelledby="opening-heading" className="space-y-3">
          <h2 id="opening-heading" className="text-lg font-semibold">
            Set the opening balance
          </h2>
          <OpeningBalanceForm accountId={a.id} accountType={a.type === "credit_card" ? "liability" : "asset"} today={today} financial />
        </section>
      ) : null}
      <section aria-labelledby="holders-heading" className="space-y-3">
        <h2 id="holders-heading" className="text-lg font-semibold">
          Who holds it
        </h2>
        <ul className="space-y-3">
          {history.map((v) => (
            <li key={v.id} className="rounded-card border border-line-subtle p-3">
              <p className="text-sm text-fg-secondary">
                From {displayDate(v.effective_from)}
                {v.reason ? `: ${v.reason}` : ""}
              </p>
              <ul className="mt-1 text-sm">
                {v.shares.map((s) => (
                  <li key={s.person_id}>
                    {s.display_name}: {s.legal_pct}% by name, {s.responsibility_pct}% pays
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
        <h3 className="text-base font-semibold">Change who holds it</h3>
        <HoldingsEditor
          accountId={a.id}
          people={peopleList}
          today={today}
          initial={(current?.shares ?? []).map((s) => ({
            personId: s.person_id,
            legal: s.legal_pct,
            responsibility: s.responsibility_pct,
            linked: s.legal_pct === s.responsibility_pct,
          }))}
        />
        {!canEdit ? <p className="text-sm text-fg-muted">Only the owner can change this.</p> : null}
      </section>
      <section aria-labelledby="coverage-heading" className="space-y-3">
        <h2 id="coverage-heading" className="text-lg font-semibold">
          Statement coverage
        </h2>
        {a.statements_expected ? (
          <CoverageMap months={coverage.data?.months ?? []} label="Statement coverage by month" />
        ) : (
          <p className="text-fg-secondary">Statements aren&apos;t expected for this account, so none are marked missing.</p>
        )}
        <Link href="/coverage" className="text-sm underline">
          See every missing statement
        </Link>
      </section>
      <section aria-labelledby="statements-heading" className="space-y-3">
        <h2 id="statements-heading" className="text-lg font-semibold">
          Statements
        </h2>
        {(statements.data?.results ?? []).length === 0 ? (
          <p className="text-fg-secondary">No statements added yet.</p>
        ) : (
          <ul className="divide-y divide-line-subtle">
            {(statements.data?.results ?? []).map((st) => (
              <li key={st.id} className="flex flex-wrap items-center gap-2 py-2">
                <Link href={`/accounts/${a.id}/statements/${st.id}`} className="underline">
                  {displayDate(st.period_start)} to {displayDate(st.period_end)}
                </Link>
                <span className="text-sm text-fg-secondary">{STATE_WORDS[st.state] ?? st.state}</span>
                <Money value={st.closing_balance} />
              </li>
            ))}
          </ul>
        )}
        <h3 className="text-base font-semibold">Add a statement</h3>
        <StatementForm accountId={a.id} currency={a.currency} today={today} />
      </section>
      <section aria-labelledby="entries-heading" className="space-y-2">
        <h2 id="entries-heading" className="text-lg font-semibold">
          Transactions
        </h2>
        <AccountTransactions
          accountId={a.id}
          ledgerAccountId={a.ledger_account_id}
          owing={a.type === "credit_card" || a.type === "loan"}
        />
      </section>
      <AccountUpiIds accountId={a.id} canEdit={canEdit} />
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
