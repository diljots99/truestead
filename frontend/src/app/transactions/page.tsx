import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { Suspense } from "react";

import { Transactions } from "@/components/transactions/Transactions";
import { Alert } from "@/components/ui/Alert";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";
import { householdToday } from "@/lib/dates";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { apiQuery, filtersFromParams, pagePath } from "@/lib/transactions";

export const metadata: Metadata = { title: "Transactions" };

/** Up to 10 pages of 50 of each kind; a household with more accounts than that is not expected. */
const MAX_ACCOUNT_PAGES = 10;

async function List({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const filters = filtersFromParams(await searchParams);
  const api = await serverApi();
  const { data } = await api.GET("/entries", { params: { query: apiQuery(filters) } });
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your transactions">
        Check your filters, then try again in a moment.{" "}
        <Link href={pagePath(filters)} className="underline">
          Try again
        </Link>
      </Alert>
    );
  }
  // Money accounts only: bank, wallet and card accounts, not income or expense bookkeeping ones.
  const accounts = (
    await Promise.all(
      (["asset", "liability"] as const).map(async (type) => {
        const found: { value: string; label: string }[] = [];
        let cursor: string | undefined;
        for (let page = 0; page < MAX_ACCOUNT_PAGES; page += 1) {
          const { data: list } = await api.GET("/ledger-accounts", { params: { query: { type, cursor } } });
          for (const account of list?.results ?? []) {
            if (!account.is_system) found.push({ value: account.id ?? "", label: account.name ?? "" });
          }
          cursor = list?.next ?? undefined;
          if (!cursor) break;
        }
        return found;
      }),
    )
  )
    .flat()
    .sort((a, b) => a.label.localeCompare(b.label));
  const { data: categories } = await api.GET("/categories");
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  return (
    <Transactions
      key={pagePath(filters)}
      filters={filters}
      accounts={accounts}
      categories={categoryOptions(categories ?? []).map((c) => ({ value: c.id, label: c.name }))}
      initial={data.results ?? []}
      next={data.next ?? null}
      presetsToday={newDesign ? householdToday() : undefined}
    />
  );
}

async function Heading() {
  if (await newDesignOn()) {
    return <PageHeader title="Transactions" description="Search, filter and fix anything that moved." />;
  }
  return (
    <>
      <h1 className="font-serif text-3xl font-semibold">Transactions</h1>
      <p className="max-w-reading text-fg-secondary">
        Everything that moved, across every account. Pick Categorised to browse by what it was for, or
        Uncategorised to see what still needs a category.
      </p>
    </>
  );
}

export default function TransactionsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  return (
    <div className="space-y-4">
      <Suspense fallback={<h1 className="font-serif text-3xl font-semibold">Transactions</h1>}>
        <Heading />
      </Suspense>
      <Suspense fallback={<Skeleton label="Loading your transactions" rows={6} />}>
        <List searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
