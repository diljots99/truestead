import type { Metadata } from "next";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { TrialBalanceScreen } from "@/components/records/TrialBalanceScreen";
import { PageHeader } from "@/components/ui/Page";
import { serverApi } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { displayDate } from "@/lib/dates";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Trial balance" };

async function TrialBalanceTable() {
  const api = await serverApi(); // request-time data first, then the clock (Next.js 16)
  const asOf = await requestToday();
  const { data } = await api.GET("/reports/trial-balance", { params: { query: { as_of: asOf } } });
  if (!data) {
    return <Alert tone="warning" title="Only the household owner can see the trial balance" />;
  }
  const rows = data.rows ?? [];
  if (await newDesignOn()) {
    return (
      <div className="space-y-2">
        <p className="text-sm text-fg-muted">As of {displayDate(asOf)}</p>
        <TrialBalanceScreen rows={rows as never} totals={(data.totals_by_currency ?? []) as never} />
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <p className="text-sm text-fg-muted">As of {displayDate(asOf)}</p>
      {rows.length === 0 ? (
        <p className="text-fg-secondary">Nothing recorded yet. Record your first entry to see it here.</p>
      ) : (
        <table className="w-full max-w-content text-sm">
          <caption className="sr-only">Trial balance as of {displayDate(asOf)}</caption>
          <thead className="bg-surface-sunken text-left text-fg-secondary">
            <tr>
              <th scope="col" className="p-2 font-medium">
                Account
              </th>
              <th scope="col" className="p-2 font-medium">
                Type
              </th>
              <th scope="col" className="p-2 text-right font-medium">
                Debit
              </th>
              <th scope="col" className="p-2 text-right font-medium">
                Credit
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.account_id} className="border-t border-line-subtle">
                <td className="p-2">{row.account_name}</td>
                <td className="p-2 capitalize text-fg-secondary">{row.type}</td>
                <td className="p-2 text-right">
                  <Money value={row.debit} />
                </td>
                <td className="p-2 text-right">
                  <Money value={row.credit} />
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            {(data.totals_by_currency ?? []).map((t) => (
              <tr key={t.currency} className="border-t-2 border-line-default font-medium">
                <th scope="row" colSpan={2} className="p-2 text-left">
                  Totals ({t.currency})
                </th>
                <td className="p-2 text-right">
                  <Money value={{ amount: t.debit ?? "0", currency: t.currency ?? "INR" }} />
                </td>
                <td className="p-2 text-right">
                  <Money value={{ amount: t.credit ?? "0", currency: t.currency ?? "INR" }} />
                </td>
              </tr>
            ))}
          </tfoot>
        </table>
      )}
    </div>
  );
}

export default async function TrialBalancePage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Trial balance" description="Accounting view. Debits and credits always balance." />
        <Suspense fallback={<Skeleton label="Loading the trial balance" rows={6} />}>
          <TrialBalanceTable />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Trial balance</h1>
      <p className="max-w-reading text-fg-secondary">
        Every account&apos;s balance. Debits and credits always match: if they didn&apos;t, something would be
        wrong.
      </p>
      <Suspense fallback={<Skeleton label="Loading the trial balance" rows={6} />}>
        <TrialBalanceTable />
      </Suspense>
    </div>
  );
}
