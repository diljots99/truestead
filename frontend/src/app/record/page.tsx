import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { Suspense } from "react";

import { RecordForm } from "@/components/ledger/RecordForm";
import { Alert } from "@/components/ui/Alert";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Record money in or out" };

async function RecordLoader() {
  const api = await serverApi();
  const [accounts, categories] = await Promise.all([api.GET("/ledger-accounts"), api.GET("/categories")]);
  if (!accounts.data || !categories.data) {
    return (
      <Alert tone="danger" title="Couldn't load your accounts">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  let rows = (accounts.data.results ?? []).map((a) => ({ id: a.id, name: a.name, type: a.type }));
  if (isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) {
    // UX-006 (new design): "Paid from" lists accounts that hold money, not loans, funds or insurer plans.
    const financial = await api.GET("/financial-accounts");
    const money = new Set(
      (financial.data?.results ?? [])
        .filter((f) => ["savings", "current", "salary", "cash_wallet", "prepaid_wallet", "credit_card"].includes(f.type))
        .map((f) => f.ledger_account_id),
    );
    // Other modules own ledger accounts named like "AS-1A2B3C4D5E6F" (assets, funds, plans, loans). Keep money
    // accounts and hand-made ones such as cash in hand.
    const ownedByAModule = (code: string | undefined) => /^[A-Z]{2,3}-[0-9A-F]{12}$/.test(code ?? "");
    const codes = new Map((accounts.data.results ?? []).map((a) => [a.id, a.code]));
    rows = rows.filter(
      (a) => (a.type !== "asset" && a.type !== "liability") || money.has(a.id) || !ownedByAModule(codes.get(a.id)),
    );
  }
  return (
    <RecordForm accounts={rows} categories={categoryOptions(categories.data)} today={await requestToday()} />
  );
}

export default async function RecordPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Record money"
          description="Pick what happened. Only the fields that apply are shown. Recorded entries are corrected, never edited, so nothing is lost."
          actions={<Link href="/record/split" className="inline-flex min-h-10 items-center rounded-control border border-line-input px-4 text-sm font-medium hover:bg-surface-sunken">Split a payment</Link>}
        />
        <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
          <RecordLoader />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Record money in or out</h1>
        <p className="text-fg-secondary">
          Recorded entries can&apos;t be edited later, only corrected, so nothing is lost.
        </p>
        <p className="text-fg-secondary">
          One payment covering several things? <Link href="/record/split" className="underline">Split a payment</Link>.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
        <RecordLoader />
      </Suspense>
    </div>
  );
}
