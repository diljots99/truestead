"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";

import { Money } from "@/components/Money";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { DataTable, type Column, type SortDirection } from "@/components/ui/table/DataTable";
import { type AccountRow, columnWords, toAccountRow } from "@/lib/accountTransactions";
import { api } from "@/lib/api/client";
import { displayDate } from "@/lib/dates";

const PAGE_SIZE = 50;
const LOAD_FAILED = "We couldn't load these transactions. Check your connection, then try again.";

interface Filters {
  q: string;
  from: string;
  to: string;
}
const NO_FILTERS: Filters = { q: "", from: "", to: "" };

interface Loaded {
  key: string;
  rows: AccountRow[];
  next: string | null;
  error?: string;
  moreError?: boolean;
}

/**
 * Every transaction of one account, newest first, fifty at a time. Filters and sorting are asked of
 * the server, so an account with thousands of lines never loads them all at once.
 */
export function AccountTransactions({
  accountId,
  ledgerAccountId,
  owing,
}: {
  accountId: string;
  ledgerAccountId: string;
  /** True for a card or loan: the figures are money you owe. */
  owing: boolean;
}) {
  const words = columnWords(owing);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [draft, setDraft] = useState<Filters>(NO_FILTERS);
  const [rangeError, setRangeError] = useState<string>();
  const [order, setOrder] = useState<"newest" | "oldest">("newest");
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [moreBusy, setMoreBusy] = useState(false);

  const key = JSON.stringify([accountId, filters, order, attempt]);
  const loading = loaded?.key !== key;

  async function fetchPage(cursor?: string) {
    const { data } = await api.GET("/financial-accounts/{accountId}/transactions", {
      params: {
        path: { accountId },
        query: {
          from: filters.from || undefined,
          to: filters.to || undefined,
          q: filters.q || undefined,
          order,
          cursor,
          page_size: PAGE_SIZE,
        },
      },
    });
    if (!data) throw new Error("no data");
    return {
      rows: (data.results ?? []).map((e) => toAccountRow(e, ledgerAccountId)),
      next: data.next ?? null,
    };
  }

  useEffect(() => {
    let current = true;
    fetchPage()
      .then((page) => current && setLoaded({ key, ...page }))
      .catch(() => current && setLoaded({ key, rows: [], next: null, error: LOAD_FAILED }));
    return () => {
      current = false;
    };
    // fetchPage reads only the values already in `key`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  async function loadMore() {
    setMoreBusy(true);
    try {
      const page = await fetchPage(loaded!.next!);
      setLoaded((previous) => ({
        ...previous!,
        rows: [...previous!.rows, ...page.rows],
        next: page.next,
        moreError: false,
      }));
    } catch {
      setLoaded((previous) => ({ ...previous!, moreError: true }));
    }
    setMoreBusy(false);
  }

  function apply(event: FormEvent) {
    event.preventDefault();
    if (draft.from && draft.to && draft.from > draft.to) {
      setRangeError("The start date is after the end date. Pick a start date on or before the end date.");
      return;
    }
    setRangeError(undefined);
    setFilters({ ...draft, q: draft.q.trim() });
  }

  function clear() {
    setRangeError(undefined);
    setDraft(NO_FILTERS);
    setFilters(NO_FILTERS);
  }

  const filtered = Boolean(filters.q || filters.from || filters.to);
  const columns: Column<AccountRow>[] = [
    {
      key: "date",
      header: "Date",
      sortable: true,
      render: (r) => (r.date ? displayDate(r.date) : "No date"),
    },
    {
      key: "description",
      header: "Description",
      render: (r) => (
        <Link href={`/entries/${r.entryId}`} className="underline">
          {r.description}
        </Link>
      ),
    },
    { key: "category", header: "Category", render: (r) => r.category ?? "Uncategorised" },
    {
      key: "debit",
      header: words.debit,
      numeric: true,
      render: (r) => (r.debit ? <Money value={r.debit} flow="in" /> : <span aria-hidden="true">—</span>),
    },
    {
      key: "credit",
      header: words.credit,
      numeric: true,
      render: (r) => (r.credit ? <Money value={r.credit} flow="out" /> : <span aria-hidden="true">—</span>),
    },
    {
      key: "balance",
      header: words.balance,
      numeric: true,
      render: (r) => <Money value={r.balance} reason="opening balance not set" />,
    },
    { key: "marker", header: "Checked", render: (r) => r.marker },
  ];

  return (
    <div className="space-y-3">
      <form onSubmit={apply} className="flex flex-wrap items-end gap-3" aria-label="Filter transactions">
        <Input
          label="Search descriptions"
          type="search"
          value={draft.q}
          onChange={(e) => setDraft({ ...draft, q: e.target.value })}
        />
        <Input
          label="From"
          type="date"
          value={draft.from}
          onChange={(e) => setDraft({ ...draft, from: e.target.value })}
        />
        <Input
          label="To"
          type="date"
          value={draft.to}
          error={rangeError}
          onChange={(e) => setDraft({ ...draft, to: e.target.value })}
        />
        <Button type="submit" variant="secondary">
          Apply filters
        </Button>
        {filtered ? (
          <Button variant="ghost" onClick={clear}>
            Clear filters
          </Button>
        ) : null}
      </form>
      <DataTable
        caption={`Transactions, ${words.noun.toLowerCase()}`}
        columns={columns}
        rows={loaded?.rows ?? []}
        rowKey={(r) => r.key}
        loading={loading}
        error={loaded?.error}
        onRetry={() => setAttempt((n) => n + 1)}
        sort={{
          key: "date",
          direction: (order === "oldest" ? "ascending" : "descending") satisfies SortDirection,
        }}
        onSortChange={(_, direction) => setOrder(direction === "ascending" ? "oldest" : "newest")}
        empty={
          filtered
            ? {
                title: "No transactions match",
                body: "Try a wider date range or different words.",
                action: (
                  <Button variant="secondary" onClick={clear}>
                    Clear filters
                  </Button>
                ),
              }
            : {
                title: "Nothing recorded in this account yet",
                body: "Transactions appear here once you record or import them.",
              }
        }
      />
      {loaded?.moreError ? (
        <p role="alert" className="text-sm text-danger-fg">
          {LOAD_FAILED}
        </p>
      ) : null}
      {loaded?.next ? (
        <Button variant="secondary" loading={moreBusy} onClick={loadMore}>
          Load more transactions
        </Button>
      ) : null}
    </div>
  );
}
