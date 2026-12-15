import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { GeneralLedger } from "@/components/ledger/GeneralLedger";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { PageHeader } from "@/components/ui/Page";
import { serverApi } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";
import { apiQuery, filtersFromParams, queryString } from "@/lib/generalLedger";

export const metadata: Metadata = { title: "General ledger" };

const MAX_ACCOUNT_PAGES = 10;

async function Ledger({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const api = await serverApi(); // request-time data first, then the clock (Next.js 16)
  const filters = filtersFromParams(params, await requestToday());
  const here = `/general-ledger?${queryString(filters)}`;

  const { data, response } = await api.GET("/general-ledger", {
    params: { query: { ...apiQuery(filters), page_size: 100 } },
  });
  if (!data) {
    const gone = response.status === 404;
    return (
      <Alert
        tone={gone ? "warning" : "danger"}
        title={gone ? "That account isn't available" : "Couldn't load the general ledger"}
      >
        {gone
          ? "It may belong to someone else in the household."
          : "Check your filters, then try again in a moment."}{" "}
        <Link href={gone ? "/general-ledger" : here} className="underline">
          {gone ? "Show every account" : "Try again"}
        </Link>
      </Alert>
    );
  }

  const accounts: { value: string; label: string }[] = [];
  let cursor: string | undefined;
  for (let page = 0; page < MAX_ACCOUNT_PAGES; page += 1) {
    const { data: list } = await api.GET("/ledger-accounts", { params: { query: { cursor } } });
    for (const account of list?.results ?? [])
      accounts.push({ value: account.id ?? "", label: account.name ?? "" });
    cursor = list?.next ?? undefined;
    if (!cursor) break;
  }

  return <GeneralLedger key={queryString(filters)} filters={filters} accounts={accounts} initial={data} />;
}

export default async function GeneralLedgerPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="General ledger" description="General ledger with filters by account, date, entry type and text." />
        <Suspense fallback={<Skeleton label="Loading the general ledger" rows={6} />}>
          <Ledger searchParams={searchParams} />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">General ledger</h1>
      <p className="max-w-reading text-fg-secondary">
        Every posted line of every entry, in the order it was posted, with the account on the other side. Pick
        one account to see its balance after each line.
      </p>
      <Suspense fallback={<Skeleton label="Loading the general ledger" rows={6} />}>
        <Ledger searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
